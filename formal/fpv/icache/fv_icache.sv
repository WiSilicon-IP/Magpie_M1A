// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// fv_icache.sv — bounded formal check of soc/rtl/soc_icache.v on a reduced configuration
// (256-byte window, 128-byte cache = 2 sets x 2 ways, 2 memo entries). The memories start with
// arbitrary content. The fetch port, the flash controller (AXI read slave), the control pulses
// and the direct-command mode are free inputs under their interface contracts. One word of the
// flash is symbolic: address sym_addr holds sym_data for the whole run.
//   I01 every word the cache hands to the core for sym_addr equals sym_data, unless the
//       direct-command mode was active during that request (covers: no hit on uninitialised
//       memory, no stale line after eviction / invalidation, fill buffer, memo and look-ahead)
//   I02 ack and ready are never given together or without a request; no ack when DIRECT = 0
//   I03 refill request: 8-beat burst, line aligned, inside the window, held until accepted
//   I04 RREADY is high for the whole refill
//   I05 no parity event when the memories are fault free (parity generation matches checking)
//   I06 an uncached fetch is passed to the bridge only from the idle state, and is held
//   I07 safety_o pulses exactly on the first error beat of a refill outside the direct-command
//       mode (the only unrepaired error possible with fault-free memories); that beat's word
//       reaches the core as zero (covered by I01 through the excused-request rule) [HSR-XIP-02/03]
// FAST = 1 makes the flash answer at once (AR accepted when idle, one beat per cycle) so the
// deeper scenarios (eviction, lookup hit after the memo lost the line) fit in the bound.
module fv_icache #(parameter DIRECT = 1, parameter FAST = 0) (
    input wire        clk,
    input wire        en_i, inv_i, clr_i, xip_dmode_i, xip_inv_i,
    input wire        c_req,
    input wire [31:0] c_addr,
    input wire        p_ready,
    input wire [31:0] p_rdata,
    input wire        m_arready, m_rvalid, m_rlast,
    input wire [31:0] m_rdata,
    input wire [1:0]  m_rresp
);
    reg rst_n = 1'b0; reg [3:0] t0 = 0;
    always @(posedge clk) begin if (t0 < 2) t0 <= t0 + 1; rst_n <= (t0 >= 1); end

    // symbolic constants: free initial value, never changed
    reg [31:0] sym_addr, sym_data;
    always @(posedge clk) begin sym_addr <= sym_addr; sym_data <= sym_data; end

    wire        busy_o, ev_miss_o, ev_perr_o, err_late_o, fault_o, irq_o, rerr_o, safety_o;
    wire        c_ready, c_ack, p_req, l_arready, l_rvalid, m_arvalid, m_rready;
    wire [31:0] c_rdata, l_rdata, m_araddr;
    wire [1:0]  l_rresp;
    wire [7:0]  m_arlen;
    wire [2:0]  m_arprot;

    soc_icache #(.XIP_BASE(32'h3000_0000), .XIP_MASK(32'hFFFF_FF00), .XIP_AW(8), .BYTES(128), .MEMO(2),
                 .DIRECT(DIRECT), .PARITY(1), .NEXT_LINE(1)) dut (
        .clk(clk), .rst_n(rst_n),
        .en_i(en_i), .inv_i(inv_i), .clr_i(clr_i), .xip_dmode_i(xip_dmode_i), .xip_inv_i(xip_inv_i),
        .busy_o(busy_o), .ev_miss_o(ev_miss_o), .ev_perr_o(ev_perr_o), .err_late_o(err_late_o), .fault_o(fault_o), .irq_o(irq_o), .rerr_o(rerr_o), .safety_o(safety_o),
        .c_req(c_req), .c_addr(c_addr), .c_ready(c_ready), .c_rdata(c_rdata), .c_ack(c_ack),
        .p_req(p_req), .p_ready(p_ready), .p_rdata(p_rdata),
        .l_arvalid(1'b0), .l_arready(l_arready), .l_araddr(32'h0), .l_arprot(3'b100),
        .l_rvalid(l_rvalid), .l_rready(1'b0), .l_rdata(l_rdata), .l_rresp(l_rresp),
        .m_arvalid(m_arvalid), .m_arready(m_arready), .m_araddr(m_araddr), .m_arlen(m_arlen), .m_arprot(m_arprot),
        .m_rvalid(m_rvalid), .m_rready(m_rready), .m_rdata(m_rdata), .m_rresp(m_rresp), .m_rlast(m_rlast));

    // ---------------------------------------------------------------- environment state
    reg        past_ok = 1'b0;
    reg        p_creq, p_cdone, p_dmode, p_arv, p_arr, p_preq, p_pready, p_idle;
    reg [31:0] p_caddr, p_araddr;
    reg        dm_seen;                       // direct-command mode or a bus error seen during the current request
    reg        b_act, b_dm;                   // flash model: burst in flight
    reg [31:0] b_addr; reg [7:0] b_len, b_i;
    reg        k_v, k_dm; reg [31:0] k_a;     // acknowledged word due in this cycle
    wire       c_done = c_req && (c_ready || c_ack);
    wire       req_dm = dm_seen | xip_dmode_i | (m_rvalid && m_rresp[1]);
    always @(posedge clk) begin
        past_ok <= rst_n;
        p_creq <= c_req & rst_n; p_cdone <= c_done; p_caddr <= c_addr; p_dmode <= xip_dmode_i;
        p_arv <= m_arvalid & rst_n; p_arr <= m_arready; p_araddr <= m_araddr;
        p_preq <= p_req & rst_n; p_pready <= p_ready; p_idle <= (dut.state == 3'd0);
        if (!rst_n || c_done || !c_req) dm_seen <= 1'b0; else if (xip_dmode_i || (m_rvalid && m_rresp[1])) dm_seen <= 1'b1;
        k_v <= rst_n & c_req & c_ack; k_a <= c_addr; k_dm <= req_dm;
        if (!rst_n) begin b_act <= 1'b0; b_i <= 8'd0; end
        else if (m_arvalid && m_arready) begin b_act <= 1'b1; b_addr <= m_araddr; b_len <= m_arlen; b_i <= 8'd0; b_dm <= xip_dmode_i; end
        else if (m_rvalid && m_rready) begin if (b_i == b_len) b_act <= 1'b0; else b_i <= b_i + 8'd1; end
    end

    always @(posedge clk) begin
        // ---- assumptions: fetch port (cpu_m1_top contract) ----
        assume (c_addr[1:0] == 2'b00 && c_addr[31:9] == 23'h18_0000);      // the window and 256 bytes after it
        assume (sym_addr[1:0] == 2'b00 && sym_addr[31:8] == 24'h30_0000);
        if (past_ok && p_creq && !p_cdone) assume (c_req && c_addr == p_caddr);
        // ---- assumptions: flash controller ----
        assume (!(m_arready && b_act));
        if (FAST != 0) begin assume (m_arready == !b_act); assume (m_rvalid == b_act); end
        assume (!m_rvalid || b_act);
        if (m_rvalid) assume (m_rlast == (b_i == b_len));
        if (m_rvalid && !b_dm && !m_rresp[1] && (b_addr + {22'h0, b_i, 2'b00}) == sym_addr) assume (m_rdata == sym_data);
        if (past_ok && p_dmode && !xip_dmode_i) assume (xip_inv_i);          // pulse when the mode is left
        if (!rst_n) assume (!xip_dmode_i);

        if (rst_n && past_ok) begin
            // I01
            if (k_v && k_a == sym_addr && !k_dm) I01_ack: assert (c_rdata == sym_data);
            if (c_req && c_ready && !p_req && c_addr == sym_addr && !req_dm) I01_rdy: assert (c_rdata == sym_data);
            // I02
            I02_a: assert (!(c_ack && c_ready));
            I02_b: assert (!c_ack || (c_req && DIRECT != 0 && (c_addr & 32'hFFFF_FF00) == 32'h3000_0000));
            I02_c: assert (!c_ready || c_req);
            // I03
            if (m_arvalid) I03_a: assert (m_arlen == 8'd7 && m_araddr[4:0] == 5'd0 && m_araddr[31:8] == 24'h30_0000 && m_arprot == 3'b100 && !b_act);
            if (p_arv && !p_arr) I03_b: assert (m_arvalid && m_araddr == p_araddr);
            // I04
            if (b_act) I04: assert (m_rready);
            // I05
            I05: assert (!ev_perr_o && !err_late_o && !fault_o && !dut.perr_late);
            // I06
            if (p_req && !p_preq) I06_a: assert (dut.state == 3'd0);
            if (p_preq && !p_pready) I06_b: assert (p_req);
            // I07
            I07: assert (safety_o == (dut.state == 3'd5 && m_rvalid && m_rresp[1] && !xip_dmode_i && !dut.rerr_f));
        end

        // ---- covers ----
        if (rst_n && past_ok) begin
            if (DIRECT != 0) C1_ack_b2b:  cover (k_v && c_ack && p_cdone);
            if (DIRECT == 0) C1_fb_ready: cover (dut.acc_fb && c_ready && dut.state == 3'd0);
            C2_lookup_hit:   cover (dut.lk_ok);
            if (DIRECT != 0) C3_next_line:    cover (dut.nl_hit);      // the look-ahead only runs on the acknowledged path
            C4_evict_valid:  cover (dut.lk_mis && dut.tv == 2'b11);
            C5_fill_dropped: cover (dut.fill_last && !dut.fill_good && !xip_dmode_i && !m_rresp[1]);
            C6_early_word:   cover (dut.acc_fb && dut.state == 3'd5);
            C8_refill_err:   cover (safety_o);
            if (DIRECT == 0) C7_dmode_word:   cover (c_req && c_ready && !p_req && req_dm && c_rdata != sym_data && c_addr == sym_addr);
            if (DIRECT != 0) C7_dmode_ack:    cover (k_v && k_dm && c_rdata != sym_data && k_a == sym_addr);
        end
    end
endmodule

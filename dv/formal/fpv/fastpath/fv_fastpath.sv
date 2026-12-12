// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// fv_fastpath.sv — formal check of soc/rtl/soc_mem_fastpath.v (READ_LATENCY = 1).
// The CPU native bus, the AXI entry, the slow path and the memories are free inputs under
// their interface contracts (assumptions M*). Properties:
//   F01 at most one requester drives a memory in a cycle
//   F02 no access starts on a memory while one of its reads is still returning
//   F03 the memory sees exactly the granted requester's address / strobes / write data
//   F04 ready is only given to an active request; a fetch never writes
//   F05 a fast address never reaches the AXI bridge, a slow address never gets a fast grant
//   F06 a granted data write is acknowledged in the same cycle (written exactly once)
//   F07 the returned read data is the selected memory's data in the return cycle
//   F08 bounded response: fast data access <= 8 cycles, fast fetch <= 12 cycles
//   F09 the AXI entry is told "busy" whenever a CPU read is returning on that memory
module fv_fastpath #(parameter FETCH_REG = 0) (
    input wire        clk,
    input wire        ibus_req,
    input wire [31:0] ibus_addr,
    input wire        dbus_req,
    input wire [31:0] dbus_addr,
    input wire [3:0]  dbus_wstrb,
    input wire [31:0] dbus_wdata,
    input wire        s_ibus_ready, s_dbus_ready,
    input wire [31:0] s_ibus_rdata, s_dbus_rdata,
    input wire [1:0]  x_en,
    input wire [63:0] x_addr, x_wdata,
    input wire [7:0]  x_wstrb,
    input wire [63:0] m_rdata,
    input wire [1:0]  m_rhold
);
    reg rst_n = 1'b0; reg [3:0] t0 = 0;
    always @(posedge clk) begin if (t0 < 2) t0 <= t0 + 1; rst_n <= (t0 >= 1); end

    wire        dbus_we = |dbus_wstrb;
    wire        ibus_ready, dbus_ready, s_ibus_req, s_dbus_req;
    wire [31:0] ibus_rdata, dbus_rdata;
    wire [63:0] x_rdata, m_addr, m_wdata;
    wire [1:0]  x_err, x_busy, x_rhold, x_rerr, m_en;
    wire [7:0]  m_wstrb;

    soc_mem_fastpath #(.READ_LATENCY(1), .FETCH_REG(FETCH_REG)) dut (
        .clk(clk), .rst_n(rst_n),
        .ibus_req(ibus_req), .ibus_addr(ibus_addr), .ibus_ready(ibus_ready), .ibus_rdata(ibus_rdata),
        .dbus_req(dbus_req), .dbus_addr(dbus_addr), .dbus_we(dbus_we), .dbus_wstrb(dbus_wstrb),
        .dbus_wdata(dbus_wdata), .dbus_ready(dbus_ready), .dbus_rdata(dbus_rdata),
        .s_ibus_req(s_ibus_req), .s_ibus_ready(s_ibus_ready), .s_ibus_rdata(s_ibus_rdata),
        .s_dbus_req(s_dbus_req), .s_dbus_ready(s_dbus_ready), .s_dbus_rdata(s_dbus_rdata),
        .x_en(x_en), .x_addr(x_addr), .x_wstrb(x_wstrb), .x_wdata(x_wdata), .x_rdata(x_rdata),
        .x_err(x_err), .x_busy(x_busy), .x_rhold(x_rhold), .x_rerr(x_rerr),
        .m_en(m_en), .m_addr(m_addr), .m_wstrb(m_wstrb), .m_wdata(m_wdata), .m_rdata(m_rdata),
        .m_err(2'b00), .m_busy(2'b00), .m_rhold(m_rhold), .m_rerr(2'b00));

    // ---------------------------------------------------------------- history
    reg        p_ireq, p_iready, p_dreq, p_dready, past_ok;
    reg [31:0] p_iaddr, p_daddr, p_dwdata;
    reg [3:0]  p_dwstrb;
    reg [1:0]  rd_prev, x_gap1, x_gap2, rh_prev, xp_prev;
    reg [3:0]  i_wait, d_wait, si_wait, sd_wait;
    wire [1:0] m_rd = { m_en[1] & (m_wstrb[7:4] == 4'h0), m_en[0] & (m_wstrb[3:0] == 4'h0) };
    wire i_fast = dut.i_fast, d_fast = dut.d_fast;
    always @(posedge clk) begin
        past_ok <= rst_n;
        p_ireq <= ibus_req & rst_n; p_iready <= ibus_ready; p_iaddr <= ibus_addr;
        p_dreq <= dbus_req & rst_n; p_dready <= dbus_ready; p_daddr <= dbus_addr; p_dwstrb <= dbus_wstrb; p_dwdata <= dbus_wdata;
        rd_prev <= rst_n ? m_rd : 2'b00; rh_prev <= m_rhold;
        x_gap1 <= rst_n ? x_en : 2'b00; x_gap2 <= x_gap1; xp_prev <= dut.x_pend;
        i_wait  <= (ibus_req && i_fast && !ibus_ready && rst_n) ? i_wait + 4'd1 : 4'd0;
        d_wait  <= (dbus_req && d_fast && !dbus_ready && rst_n) ? d_wait + 4'd1 : 4'd0;
        si_wait <= (s_ibus_req && !s_ibus_ready && rst_n) ? si_wait + 4'd1 : 4'd0;
        sd_wait <= (s_dbus_req && !s_dbus_ready && rst_n) ? sd_wait + 4'd1 : 4'd0;
    end

    // ------------------------------------------------------------ assumptions
    always @(posedge clk) begin
        if (!rst_n) begin
            assume (!ibus_req && !dbus_req && x_en == 2'b00);
        end else begin
            // M1 native bus: a request and its payload are held until ready
            if (past_ok && p_ireq && !p_iready) assume (ibus_req && ibus_addr == p_iaddr);
            if (past_ok && p_dreq && !p_dready) assume (dbus_req && dbus_addr == p_daddr && dbus_wstrb == p_dwstrb && dbus_wdata == p_dwdata);
            // M2 AXI entry (axi4_to_reg): never while busy, at most one access in three cycles,
            //    and none while its own read is still returning or in the cycle after (the
            //    bridge is then in its data / response states)
            assume ((x_en & x_busy) == 2'b00);
            assume ((x_en & (x_gap1 | x_gap2 | dut.x_pend | xp_prev)) == 2'b00);
            // M3 memory: read-hold only in the cycle after a read, for one cycle
            assume ((m_rhold & ~rd_prev) == 2'b00);
            // M4 slow path: ready only for a request, answers within 6 cycles
            assume (!s_ibus_ready || s_ibus_req);
            assume (!s_dbus_ready || s_dbus_req);
            assume (si_wait < 4'd6 && sd_wait < 4'd6);
            // M5 the pipeline is frozen while a fetch waits: no NEW data request is launched then
            //    (cpu_m1_top: d_fire needs !mem_stall, and mem_stall is set while the fetch is busy)
            if (past_ok && i_wait >= 4'd2 && (!p_dreq || p_dready)) assume (!dbus_req);
        end
    end

    // -------------------------------------------------------------- properties
    wire [1:0] ret = dut.returning;
    always @(posedge clk) if (rst_n && past_ok) begin
        // F01
        F01_rom:  assert (({1'b0, x_en[0]} + {1'b0, dut.d_grant[0]} + {1'b0, dut.i_issue[0]}) <= 2'd1);
        F01_sram: assert (({1'b0, x_en[1]} + {1'b0, dut.d_grant[1]} + {1'b0, dut.i_issue[1]}) <= 2'd1);
        // F02
        F02: assert ((m_en & ret) == 2'b00);
        // F03
        if (dut.d_grant[0]) F03_d0: assert (m_addr[31:0]  == dbus_addr && m_wstrb[3:0] == dbus_wstrb);
        if (dut.d_grant[1]) F03_d1: assert (m_addr[63:32] == dbus_addr && m_wstrb[7:4] == dbus_wstrb && m_wdata[63:32] == dbus_wdata);
        if (dut.i_grant[0]) F03_i0: assert (m_addr[31:0]  == ibus_addr && m_wstrb[3:0] == 4'h0);
        if (dut.i_grant[1]) F03_i1: assert (m_addr[63:32] == ibus_addr && m_wstrb[7:4] == 4'h0);
        if (x_en[0])        F03_x0: assert (m_addr[31:0]  == x_addr[31:0]  && m_wstrb[3:0] == x_wstrb[3:0] && m_wdata[31:0]  == x_wdata[31:0]);
        if (x_en[1])        F03_x1: assert (m_addr[63:32] == x_addr[63:32] && m_wstrb[7:4] == x_wstrb[7:4] && m_wdata[63:32] == x_wdata[63:32]);
        // F04
        F04_i: assert (!ibus_ready || ibus_req);
        F04_d: assert (!dbus_ready || dbus_req);
        if (dut.i_issue[0] && !x_en[0] && !dut.d_grant[0]) F04_ro0: assert (m_wstrb[3:0] == 4'h0);
        // F05
        F05_si: assert (!(s_ibus_req && i_fast));
        F05_sd: assert (!(s_dbus_req && d_fast));
        F05_gi: assert (!(|dut.i_grant) || i_fast);
        F05_gd: assert (!(|dut.d_grant) || d_fast);
        F05_rom_wr: assert (!(dut.d_grant[0] && dbus_we));
        // F06
        if (|dut.d_grant && dbus_we) F06: assert (dbus_ready);
        // F07
        if (dut.i_pend && ibus_ready) F07_i: assert (ibus_rdata == (dut.i_pmem ? m_rdata[63:32] : m_rdata[31:0]));
        if (dut.d_pend && dbus_ready) F07_d: assert (dbus_rdata == (dut.d_pmem ? m_rdata[63:32] : m_rdata[31:0]));
        if (dut.i_pend) F07_ih: assert (ibus_ready == !(dut.i_pmem ? m_rhold[1] : m_rhold[0]));
        // F08 (bounded model check only: the wait counters are not inductive invariants)
`ifdef FV_LIVE
        F08_d: assert (d_wait <= 4'd8);
        F08_i: assert (i_wait <= 4'd12);
`endif
        // F10 (FETCH_REG): the registered fetch request is the one the CPU is still holding
        if (dut.ia_v) F10: assert (ibus_req && dut.ia_addr == ibus_addr && dut.ia_hit == dut.i_hit && (|dut.ia_hit) && !dut.i_pend);
        // F09
        if (dut.i_pend) F09_i: assert (x_busy[dut.i_pmem]);
        if (dut.d_pend) F09_d: assert (x_busy[dut.d_pmem]);
    end

    // ------------------------------------------------------------------ covers
    reg [3:0] iw_done;
    always @(posedge clk) if (rst_n && past_ok) begin
        C1_fetch_1wait:  cover (ibus_ready && dut.i_pend && i_wait == (FETCH_REG ? 4'd2 : 4'd1));
        C2_both_mems:    cover (dut.i_grant[0] && dut.d_grant[1]);
        C3_d_over_i:     cover (dut.d_grant[0] && ibus_req && dut.i_hit[0] && !dut.i_pend);
        C4_x_over_cpu:   cover (x_en[1] && dbus_req && dut.d_hit[1] && !dut.d_pend);
        C5_rhold:        cover (dut.d_pend && m_rhold[dut.d_pmem]);
        C6_write_0wait:  cover (dbus_req && dbus_we && dbus_ready && d_wait == 4'd0 && d_fast);
    end
endmodule

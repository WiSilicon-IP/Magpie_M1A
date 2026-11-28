// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// soc_sysctl.v -- SoC control block, APB4 slot 7 (0x1000_7000)
// -----------------------------------------------------------------------------
// 0x000 RST_CAUSE   [0] POR/pin  [1] watchdog  [2] debugger ndmreset  [3] safety error (W1C)
// 0x004 BERR_STAT   [0] VALID (W1C)  [1] WRITE  [2] FETCH  [3] OVERFLOW (W1C)
//                   [5:4] RESP (2 = SLVERR, 3 = DECERR)
// 0x008 BERR_ADDR   address of the first failing bus access (held while VALID)
// 0x00C BERR_IE     [0] enable bus-error interrupt (PLIC source 8)
// 0x010 WFI_CG_EN [0] gate the CPU clock while idle (reset 0)
// 0x014 SAFETY_CTRL [0] MAJOR_RST_EN: a major safety error resets the system (reset 1)
//                   [31] LOCK: write 1 to freeze this register until the next reset
// 0x018 SAFETY_STAT [0] LOCKSTEP_ERR (W1C, POR domain)  [1] ECC_UE (W1C, POR domain)
//                   [8] lockstep comparison active  [9] lockstep present  [10] ECC present
// 0x01C LOCKSTEP_TEST  write [0]=1: one self-test pulse (flips one compared bit);
//                   write [1]=1: clear the lockstep checker's error flag
// 0x020 ECC_STAT    [0] CE seen (W1C)  [1] UE seen (W1C)  [2] last error in SRAM (0 = ROM)
// 0x024 ECC_ADDR    byte offset of the last ECC error inside its memory
// 0x028 ECC_CNT     corrected-error counter, 16 bit saturating; any write clears it
// 0x02C ECC_CTRL    [1:0] SRAM error injection (1 = one bit, 2 = two bits on each write)
//                   [8] corrected-error interrupt enable (PLIC source 8)
// Major safety errors = lockstep mismatch, uncorrectable memory error. Minor = corrected
// memory error. Registers 0x014..0x02C read 0 / ignore writes for absent features.
// 0xFFC IPID        0x5359_0100 ("SY", v1.0)
//
// Why: the frozen M1A core has no bus-error input, so AXI SLVERR/DECERR cannot
// raise a precise access fault. This block records the first error and raises
// an interrupt (imprecise reporting) until a core revision adds precise faults.
// =============================================================================
module soc_sysctl (
    input  wire        pclk,
    input  wire        presetn,      // system reset
    input  wire        pclken,
    input  wire        psel,
    input  wire        penable,
    input  wire        pwrite,
    input  wire [11:0] paddr,
    input  wire [31:0] pwdata,
    input  wire [3:0]  pstrb,
    output reg  [31:0] prdata,
    output wire        pready,
    output wire        pslverr,
    // reset cause from soc_rstgen (POR-domain register) and its clear strobe
    input  wire [3:0]  rst_cause_i,
    output wire [3:0]  rst_cause_clr_o,
    // safety (lockstep / memory ECC)
    input  wire        has_lockstep_i,
    input  wire        has_ecc_i,
    input  wire [1:0]  safety_flags_i,       // POR domain: [0] lockstep, [1] ECC UE
    output wire [1:0]  safety_flags_clr_o,
    input  wire        lockstep_cmp_en_i,
    output wire        lockstep_selftest_o,
    output wire        lockstep_err_clr_o,
    output reg         major_rst_en_o,
    input  wire        ecc_ce_i,             // pulse
    input  wire        ecc_ue_i,             // pulse
    input  wire        ecc_src_sram_i,       // valid with ecc_ce_i / ecc_ue_i
    input  wire [31:0] ecc_addr_i,
    output reg  [1:0]  ecc_inject_o,
    // bus error event (one-cycle pulse)
    input  wire        berr_i,
    input  wire        berr_multi_i,
    input  wire [31:0] berr_addr_i,
    input  wire        berr_write_i,
    input  wire        berr_fetch_i,
    input  wire [1:0]  berr_resp_i,
    output wire        irq_o,
    output reg         wfi_cg_en_o
);
    assign pready  = 1'b1;
    assign pslverr = 1'b0;

    wire wr = psel && penable && pwrite && pclken;
    wire [9:0] widx = paddr[11:2];

    reg        v_q, ovf_q, wr_q, fetch_q, ie_q;
    reg [1:0]  resp_q;
    reg [31:0] addr_q;

    assign rst_cause_clr_o = (wr && widx == 10'h000 && pstrb[0]) ? pwdata[3:0] : 4'b0000;

    reg        ctrl_lock_q, ecc_ce_q, ecc_ue_q, ecc_src_q, ecc_ie_q;
    reg [31:0] ecc_addr_q;
    reg [15:0] ecc_cnt_q;
    assign safety_flags_clr_o  = (wr && widx == 10'h006 && pstrb[0]) ? pwdata[1:0] : 2'b00;
    assign lockstep_selftest_o = wr && widx == 10'h007 && pstrb[0] && pwdata[0];
    assign lockstep_err_clr_o  = wr && widx == 10'h007 && pstrb[0] && pwdata[1];

    always @(*) begin
        prdata = 32'h0;
        case (widx)
            10'h000: prdata = {28'h0, rst_cause_i};
            10'h001: prdata = {26'h0, resp_q, ovf_q, fetch_q, wr_q, v_q};
            10'h002: prdata = addr_q;
            10'h003: prdata = {31'h0, ie_q};
            10'h004: prdata = {31'h0, wfi_cg_en_o};
            10'h005: prdata = {ctrl_lock_q, 30'h0, major_rst_en_o};
            10'h006: prdata = {21'h0, has_ecc_i, has_lockstep_i, lockstep_cmp_en_i, 6'h0, safety_flags_i};
            10'h008: prdata = {29'h0, ecc_src_q, ecc_ue_q, ecc_ce_q};
            10'h009: prdata = ecc_addr_q;
            10'h00A: prdata = {16'h0, ecc_cnt_q};
            10'h00B: prdata = {23'h0, ecc_ie_q, 6'h0, ecc_inject_o};
            10'h3FF: prdata = 32'h5359_0100;
            default: prdata = 32'h0;
        endcase
    end

    wire clr_v   = wr && widx == 10'h001 && pstrb[0] && pwdata[0];
    wire clr_ovf = wr && widx == 10'h001 && pstrb[0] && pwdata[3];

    always @(posedge pclk or negedge presetn) begin
        if (!presetn) begin
            v_q <= 1'b0; ovf_q <= 1'b0; wr_q <= 1'b0; fetch_q <= 1'b0;
            resp_q <= 2'b00; addr_q <= 32'h0; ie_q <= 1'b0; wfi_cg_en_o <= 1'b0;
            major_rst_en_o <= 1'b1; ctrl_lock_q <= 1'b0;
            ecc_ce_q <= 1'b0; ecc_ue_q <= 1'b0; ecc_src_q <= 1'b0; ecc_ie_q <= 1'b0;
            ecc_addr_q <= 32'h0; ecc_cnt_q <= 16'h0; ecc_inject_o <= 2'b00;
        end else begin
            if (wr && widx == 10'h005 && !ctrl_lock_q) begin
                if (pstrb[0]) major_rst_en_o <= pwdata[0];
                if (pstrb[3]) ctrl_lock_q    <= pwdata[31];
            end
            if (wr && widx == 10'h008 && pstrb[0]) begin
                if (pwdata[0]) ecc_ce_q <= 1'b0;
                if (pwdata[1]) ecc_ue_q <= 1'b0;
            end
            if (wr && widx == 10'h00A) ecc_cnt_q <= 16'h0;
            if (wr && widx == 10'h00B && has_ecc_i) begin
                if (pstrb[0]) ecc_inject_o <= pwdata[1:0];
                if (pstrb[1]) ecc_ie_q     <= pwdata[8];
            end
            if (ecc_ce_i || ecc_ue_i) begin
                ecc_src_q  <= ecc_src_sram_i;
                ecc_addr_q <= ecc_addr_i;
            end
            if (ecc_ce_i) begin
                ecc_ce_q <= 1'b1;
                if (ecc_cnt_q != 16'hFFFF) ecc_cnt_q <= ecc_cnt_q + 16'd1;
            end
            if (ecc_ue_i) ecc_ue_q <= 1'b1;
            if (wr && widx == 10'h003 && pstrb[0]) ie_q <= pwdata[0];
            if (wr && widx == 10'h004 && pstrb[0]) wfi_cg_en_o <= pwdata[0];
            if (clr_ovf) ovf_q <= 1'b0;
            if (berr_i && berr_multi_i) ovf_q <= 1'b1;   // >1 error in one cycle; V-already-set case below honours clr_v
            if (berr_i && (v_q && !clr_v)) begin
                ovf_q <= 1'b1;                     // keep the first error
            end else if (berr_i) begin
                v_q     <= 1'b1;
                addr_q  <= berr_addr_i;
                wr_q    <= berr_write_i;
                fetch_q <= berr_fetch_i;
                resp_q  <= berr_resp_i;
            end else if (clr_v) begin
                v_q <= 1'b0;
            end
        end
    end

    assign irq_o = (v_q && ie_q) || (ecc_ce_q && ecc_ie_q);
endmodule

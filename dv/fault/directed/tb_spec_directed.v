// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// Directed speculation tests (lane/fault): bare `core` (RV32A=1, PMP 8 entries), one shared
// instruction/data memory (code may be patched by stores + fence.i), TOHOST at 0x3f0:
// firmware writes 1 = pass, any other value = failure code. Watchdog 20000 cycles.
`timescale 1ns / 1ns
module tb_spec_directed;
    reg         clk = 1'b0, resetn = 1'b0;
    wire        trap;
    wire [31:0] i_mem_addr, d_mem_addr, d_mem_wdata, dbg_pc, dbg_instr, dm_rdata;
    wire        i_mem_en, d_mem_valid, dm_halted, debug_mode, dm_err;
    wire [ 3:0] d_mem_wstrb;
    wire [ 2:0] dbg_state;
    reg  [31:0] i_mem_rdata, d_mem_rdata;
    localparam MEM_SIZE = 4096;
    localparam TOHOST   = 32'h0000_03f0;
    reg [31:0] memory [0:MEM_SIZE-1];
    integer i;
    initial begin
        for (i = 0; i < MEM_SIZE; i = i + 1) memory[i] = 32'h0000_0013;   // nop: no X on wrong paths
        $readmemh("firmware.hex", memory);
    end
    wire [11:0] i_word_idx = i_mem_addr[13:2];
    wire [11:0] d_word_idx = d_mem_addr[13:2];
    core #(.RV32A(1), .PMP_ENTRIES(8)) dut (
        .clk(clk), .resetn(resetn), .reset_pc(32'h0), .trap(trap), .core_wfi(), .mem_stall(1'b0),
        .i_mem_addr(i_mem_addr), .i_mem_en(i_mem_en), .i_mem_rdata(i_mem_rdata),
        .d_mem_valid(d_mem_valid), .d_mem_addr(d_mem_addr), .d_mem_wdata(d_mem_wdata),
        .d_mem_wstrb(d_mem_wstrb), .d_mem_rdata(d_mem_rdata),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .dm_halt_req(1'b0), .dm_resume_req(1'b0), .dm_hart_halted(dm_halted), .debug_mode_o(debug_mode),
        .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'h0), .dm_acc_wdata(32'h0),
        .dm_acc_rdata(dm_rdata), .dm_acc_err(dm_err), .dbg_pc(dbg_pc), .dbg_instr(dbg_instr), .dbg_state(dbg_state),
        .bp_pred_taken_o(), .bp_pred_target_o(), .bp_ext_taken_i(1'b0), .bp_ext_target_i(32'h0));
    always #5 clk = ~clk;
    always @(posedge clk) begin
        if (i_mem_en) i_mem_rdata <= memory[i_word_idx];
        if (d_mem_valid) begin
            d_mem_rdata <= memory[d_word_idx];
            if (d_mem_wstrb[0]) memory[d_word_idx][ 7: 0] <= d_mem_wdata[ 7: 0];
            if (d_mem_wstrb[1]) memory[d_word_idx][15: 8] <= d_mem_wdata[15: 8];
            if (d_mem_wstrb[2]) memory[d_word_idx][23:16] <= d_mem_wdata[23:16];
            if (d_mem_wstrb[3]) memory[d_word_idx][31:24] <= d_mem_wdata[31:24];
        end
    end
    integer watchdog = 0, sc_fail = 0, bp_mem_redirects = 0;
    initial begin repeat (6) @(posedge clk); resetn = 1'b1; end
    always @(posedge clk) if (resetn) begin
        watchdog <= watchdog + 1;
        if (dut.pc_redirect && dut.redirect_from_mem) bp_mem_redirects <= bp_mem_redirects + 1;
        if (dut.ex_mem_valid_r && dut.ex_mem_is_amo_r && dut.ex_mem_sc_fail && !dut.core_mem_stall) sc_fail <= sc_fail + 1;
        if (watchdog > 20000) begin $display("FAIL: watchdog pc=%08x", dbg_pc); $finish; end
        if (d_mem_valid && |d_mem_wstrb && d_mem_addr == TOHOST) begin
            if (d_mem_wdata == 32'h1) $display("PASS: spec directed (sc_fail=%0d mem_redirects=%0d)", sc_fail, bp_mem_redirects);
            else $display("FAIL: spec directed code=%08x (sc_fail=%0d mem_redirects=%0d)", d_mem_wdata, sc_fail, bp_mem_redirects);
            $finish;
        end
    end
endmodule

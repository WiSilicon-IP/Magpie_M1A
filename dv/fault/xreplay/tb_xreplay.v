// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// Formal-trace replay (lane/fault): drives every core input from a vector file made by
// vcd2vec.py from a lane/formal xcells cover trace, so the exact reset-to-cell sequence the
// prover found is re-run in simulation with dv/cov/spec_cross_cov.sv bound in. Directed
// closure for cells that random stimulus does not reach (seeds: formal/fpv/xcells).
//   +VEC=<file>  +NVEC=<n>   parameters RV32A / PMP_ENTRIES as in the formal config
`timescale 1ns/1ns
module tb_xreplay;
    parameter RV32A = 0, PMP_ENTRIES = 0;
    reg clk = 0;
    reg [127:0] vec [0:255];
    integer n = 0, k = 0;
    string vf;
    reg resetn = 0, mem_stall = 0, irq_p = 0, mtip = 0, msip = 0, meip = 0, hreq = 0, rreq = 0, acc_en = 0, acc_wr = 0;
    reg [31:0] i_rdata = 32'h13, d_rdata = 0, acc_wdata = 0;
    reg [15:0] acc_regno = 0;
    wire [31:0] i_mem_addr, d_mem_addr, d_mem_wdata, dm_acc_rdata, dbg_pc, dbg_instr;
    wire i_mem_en, d_mem_valid, trap, halted, dmode, acc_err;
    wire [3:0] d_mem_wstrb; wire [2:0] dbg_state;
    core #(.RV32A(RV32A), .PMP_ENTRIES(PMP_ENTRIES)) u_core (
        .clk(clk), .resetn(resetn), .reset_pc(32'h0), .trap(trap), .core_wfi(), .mem_stall(mem_stall),
        .i_mem_addr(i_mem_addr), .i_mem_en(i_mem_en), .i_mem_rdata(i_rdata),
        .d_mem_valid(d_mem_valid), .d_mem_addr(d_mem_addr), .d_mem_wdata(d_mem_wdata), .d_mem_wstrb(d_mem_wstrb),
        .d_mem_rdata(d_rdata), .irq_external_pulse(irq_p), .mtip(mtip), .msip(msip), .meip(meip),
        .dm_halt_req(hreq), .dm_resume_req(rreq), .dm_hart_halted(halted), .debug_mode_o(dmode),
        .dm_acc_en(acc_en), .dm_acc_write(acc_wr), .dm_acc_regno(acc_regno), .dm_acc_wdata(acc_wdata),
        .dm_acc_rdata(dm_acc_rdata), .dm_acc_err(acc_err), .dbg_pc(dbg_pc), .dbg_instr(dbg_instr), .dbg_state(dbg_state),
        .bp_pred_taken_o(), .bp_pred_target_o(), .bp_ext_taken_i(1'b0), .bp_ext_target_i(32'h0));
    always #5 clk = ~clk;
    initial begin
        if (!$value$plusargs("VEC=%s", vf)) vf = "vec.hex";
        if (!$value$plusargs("NVEC=%d", n)) n = 0;
        $readmemh(vf, vec);
        for (k = 0; k < n; k = k + 1) begin
            {resetn, mem_stall, i_rdata, d_rdata, irq_p, mtip, msip, meip, hreq, rreq, acc_en, acc_wr, acc_regno, acc_wdata} = vec[k][121:0];
            @(posedge clk); #1;
        end
        repeat (2) @(posedge clk);
        $display("XREPLAY done %0d cycles", n);
        $finish;
    end
endmodule

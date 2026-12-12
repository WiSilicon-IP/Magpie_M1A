// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb;
  reg clk=0, resetn=0, resume_req=0;
  wire [31:0] iaddr;
  wire ien, halted, debug_mode;
  reg [31:0] idata=32'h00000013;
  always #5 clk=~clk;
  always @(posedge clk) if (ien) idata <= 32'h00000013;
  core dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(1'b0),
    .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
    .d_mem_valid(), .d_mem_addr(), .d_mem_wdata(), .d_mem_wstrb(), .d_mem_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(1'b0), .dm_resume_req(resume_req), .dm_hart_halted(halted), .debug_mode_o(debug_mode),
    .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  initial begin
    repeat(4) @(negedge clk); resetn=1;
    repeat(8) @(negedge clk);
    resume_req=1; #1;
    if (debug_mode !== 0 || dut.debug_resume_exit !== 0) $fatal(1,"resume outside debug affected core");
    repeat(3) @(negedge clk);
    resume_req=0;
    repeat(4) @(negedge clk);
    if (debug_mode !== 0 || halted !== 0) $fatal(1,"unexpected halt");
    $display("PASS: resume request ignored outside debug"); $finish;
  end
  initial begin #5000; $fatal(1,"timeout"); end
endmodule

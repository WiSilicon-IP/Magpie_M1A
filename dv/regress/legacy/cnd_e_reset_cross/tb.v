// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb;
  reg clk=0, resetn=0;
  wire [31:0] iaddr;
  wire ien;
  reg [31:0] idata=32'h00130013;
  always #5 clk=~clk;
  core #(.RESET_PC(32'd2)) dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(1'b0),
    .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
    .d_mem_valid(), .d_mem_addr(), .d_mem_wdata(), .d_mem_wstrb(), .d_mem_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(1'b0), .dm_resume_req(1'b0), .dm_hart_halted(), .debug_mode_o(),
    .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  initial begin
    repeat(4) @(negedge clk);
    if (dut.warmup !== 1 || dut.at_cross_boundary !== 1 || dut.core_mem_stall !== 0)
      $fatal(1,"reset cross boundary combination absent");
    resetn=1;
    @(negedge clk);
    if (dut.cross_assemble !== 0) $fatal(1,"assembled during warmup");
    @(negedge clk);
    if (dut.cross_assemble !== 1) $fatal(1,"failed to assemble after warmup");
    $display("PASS: reset cross-boundary warmup"); $finish;
  end
  initial begin #5000; $fatal(1,"timeout"); end
endmodule

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb;
  reg clk=0, resetn=0, halt_req=0, resume_req=0, mem_stall=0;
  wire [31:0] iaddr;
  wire ien, halted;
  reg [31:0] idata=32'h13;
  always #5 clk=~clk;
  always @(posedge clk) if (ien) idata <= 32'h00000013;
  core dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(mem_stall),
    .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
    .d_mem_valid(), .d_mem_addr(), .d_mem_wdata(), .d_mem_wstrb(), .d_mem_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(halt_req), .dm_resume_req(resume_req), .dm_hart_halted(halted), .debug_mode_o(),
    .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  reg [31:0] saved_dpc;
  initial begin
    repeat(4) @(negedge clk); resetn=1;
    repeat(8) @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(halted); @(negedge clk); saved_dpc=dut.dpc_o; mem_stall=1; resume_req=1;
    @(negedge clk); resume_req=0;
    repeat(4) begin @(negedge clk); if (!halted) $fatal(1,"resumed during stall"); end
    mem_stall=0; #1;
    if (!dut.pc_redirect || dut.redirect_target !== saved_dpc) $fatal(1,"missing resume redirect");
    @(negedge clk);
    if (halted || iaddr !== saved_dpc) $fatal(1,"resume PC=%h expected=%h",iaddr,saved_dpc);
    $display("PASS: pulse resume retained during memory stall"); $finish;
  end
  initial begin #5000; $fatal(1,"timeout"); end
endmodule

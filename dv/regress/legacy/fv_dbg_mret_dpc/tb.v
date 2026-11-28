// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb;
  reg clk=0, resetn=0, halt_req=0, resume_req=0, acc_en=0;
  wire [31:0] iaddr;
  wire ien, halted;
  reg [31:0] idata=32'h13;
  always #5 clk=~clk;
  always @(posedge clk) if (ien) case (iaddr)
    32'h0: idata <= 32'h04000093; // addi x1,x0,64
    32'h4: idata <= 32'h34109073; // csrw mepc,x1
    32'h8: idata <= 32'h30200073; // mret
    default: idata <= 32'h00000013;
  endcase
  core dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(1'b0),
    .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
    .d_mem_valid(), .d_mem_addr(), .d_mem_wdata(), .d_mem_wstrb(), .d_mem_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(halt_req), .dm_resume_req(resume_req), .dm_hart_halted(halted), .debug_mode_o(),
    .dm_acc_en(acc_en), .dm_acc_write(1'b1), .dm_acc_regno(16'h07b0), .dm_acc_wdata(32'h4),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  initial begin
    repeat(4) @(negedge clk); resetn=1;
    wait(dut.ex_mem_valid_r && dut.ex_mem_is_mret_r);
    @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(dut.debug_halt_enter);
    if (!dut.ex_wb_is_mret_r) $fatal(1,"halt did not coincide with mret WB");
    wait(halted); #1;
    if (dut.dpc_o !== 32'h40) $fatal(1,"mret halt dpc=%h",dut.dpc_o);
    @(negedge clk); resetn=0;
    repeat(4) @(negedge clk); resetn=1;
    wait(dut.ex_mem_valid_r && dut.ex_mem_pc_r==4);
    @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(halted); #1;
    if (dut.dpc_o !== 32'h8) $fatal(1,"setup halt dpc=%h",dut.dpc_o);
    @(negedge clk); acc_en=1;
    @(negedge clk); acc_en=0; resume_req=1;
    @(negedge clk); resume_req=0;
    wait(!halted);
    wait(halted); #1;
    if (dut.dpc_o !== 32'h40 || dut.u_csr.dcsr_cause_reg !== 3'd4)
      $fatal(1,"step mret dpc=%h cause=%d",dut.dpc_o,dut.u_csr.dcsr_cause_reg);
    $display("PASS: halt and step at mret save mepc"); $finish;
  end
  initial begin #5000; $fatal(1,"timeout"); end
endmodule

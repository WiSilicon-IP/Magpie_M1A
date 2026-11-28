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
    32'h0: idata <= 32'h000080b7; // lui x1,8 (dcsr.ebreakm)
    32'h4: idata <= 32'h00000013; // nop
    32'h8: idata <= 32'h00100073; // ebreak
    default: idata <= 32'h00000013;
  endcase
  core dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(1'b0),
    .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
    .d_mem_valid(), .d_mem_addr(), .d_mem_wdata(), .d_mem_wstrb(), .d_mem_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(halt_req), .dm_resume_req(resume_req), .dm_hart_halted(halted), .debug_mode_o(),
    .dm_acc_en(acc_en), .dm_acc_write(1'b1), .dm_acc_regno(16'h7b0), .dm_acc_wdata(32'h8000),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  initial begin
    repeat(4) @(negedge clk); resetn=1;
    wait(dut.ex_mem_valid_r && dut.ex_mem_pc_r==0);
    @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(halted);
    @(negedge clk); acc_en=1;
    @(negedge clk); acc_en=0; resume_req=1;
    @(negedge clk); resume_req=0;
    wait(!halted);
    wait(dut.ex_mem_valid_r && dut.ex_mem_is_ebreak_r);
    @(negedge clk); halt_req=1;
    @(posedge clk); #1;
    if (!dut.debug_halt_enter || !dut.ex_wb_is_ebreak_r || !dut.debug_halt_pending)
      $fatal(1,"enter=%b wb=%b pending=%b mode=%b ebreakm=%b",dut.debug_halt_enter,dut.ex_wb_is_ebreak_r,dut.debug_halt_pending,dut.debug_mode,dut.dcsr_ebreakm);
    @(negedge clk); halt_req=0;
    wait(halted); #1;
    if (dut.dpc_o !== 32'h8 || dut.u_csr.dcsr_cause_reg !== 3'd1) $fatal(1,"ebreak dpc=%h cause=%d", dut.dpc_o, dut.u_csr.dcsr_cause_reg);
    // Exercise coincident cause inputs to the entry arbiter. The core has no
    // resethaltreq input; that case belongs to the DM integration.
    force dut.wb_take_trigger=1; force dut.wb_ebreak_debug_entry=1;
    force dut.debug_halt_pending=1; force dut.debug_step_pending=1; #1;
    if (dut.debug_halt_cause_w !== 2) $fatal(1,"trigger priority");
    force dut.wb_take_trigger=0; #1;
    if (dut.debug_halt_cause_w !== 1) $fatal(1,"ebreak priority");
    force dut.wb_ebreak_debug_entry=0; #1;
    if (dut.debug_halt_cause_w !== 3) $fatal(1,"halt priority");
    force dut.debug_halt_pending=0; force dut.dm_halt_req=1; #1;
    if (dut.debug_halt_cause_w !== 3) $fatal(1,"new haltreq must beat step");
    force dut.dm_halt_req=0; #1;
    if (dut.debug_halt_cause_w !== 4) $fatal(1,"step priority");
    $display("PASS: ebreak entry and supported cause priorities"); $finish;
  end
  initial begin #5000; $fatal(1,"timeout"); end
endmodule

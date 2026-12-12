// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb;
  reg clk=0, resetn=0, halt_req=0, trap_case=0, sc_case=0;
  wire [31:0] iaddr, daddr, dwdata;
  wire ien, halted, dvalid;
  wire [3:0] wstrb;
  reg [31:0] idata=32'h13;
  integer stores=0;
  always #5 clk=~clk;
  always @(posedge clk) begin
    if (ien) case (iaddr)
      0: idata <= 32'h08000093; // addi x1,x0,128
      4: idata <= 32'h00100113; // addi x2,x0,1
      8: idata <= sc_case ? 32'h1000a1af : (trap_case ? 32'hffffffff : 32'h00000193);
      12: idata <= sc_case ? (trap_case ? 32'hffffffff : 32'h00000193) : 32'h0020a22f;
      16: idata <= sc_case ? 32'h1820a22f : 32'h00000013;
      default: idata <= 32'h00000013;
    endcase
    if (resetn && dvalid && |wstrb) stores <= stores+1;
  end
  core #(.RV32A(1)) dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(1'b0),
    .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
    .d_mem_valid(dvalid), .d_mem_addr(daddr), .d_mem_wdata(dwdata), .d_mem_wstrb(wstrb), .d_mem_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(halt_req), .dm_resume_req(1'b0), .dm_hart_halted(halted), .debug_mode_o(),
    .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  initial begin
    repeat(4) @(negedge clk); resetn=1;
    wait(dut.ex_mem_valid_r && dut.ex_mem_pc_r == 8);
    @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(halted); #1;
    if (stores != 0 || dut.dpc_o != 12) $fatal(1,"halt stores=%0d dpc=%h",stores,dut.dpc_o);
    @(negedge clk); resetn=0; trap_case=1;
    repeat(4) @(negedge clk); resetn=1;
    wait(dut.wb_trap_enter); #1;
    if (stores != 0 || dut.wb_trap_cause != 2) $fatal(1,"trap stores=%0d cause=%h",stores,dut.wb_trap_cause);
    // Repeat with an LR-created reservation and a younger successful SC.
    @(negedge clk); resetn=0; trap_case=0; sc_case=1;
    repeat(4) @(negedge clk); resetn=1;
    wait(dut.ex_mem_valid_r && dut.ex_mem_pc_r == 12);
    @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(halted); #1;
    if (stores != 0 || dut.dpc_o != 16) $fatal(1,"SC halt stores=%0d dpc=%h",stores,dut.dpc_o);
    @(negedge clk); resetn=0; trap_case=1;
    repeat(4) @(negedge clk); resetn=1;
    wait(dut.wb_trap_enter); #1;
    if (stores != 0 || dut.wb_trap_cause != 2) $fatal(1,"SC trap stores=%0d cause=%h",stores,dut.wb_trap_cause);
    $display("PASS: older halt and synchronous trap precede AMO and SC stores"); $finish;
  end
  initial begin #10000; $fatal(1,"timeout"); end
endmodule

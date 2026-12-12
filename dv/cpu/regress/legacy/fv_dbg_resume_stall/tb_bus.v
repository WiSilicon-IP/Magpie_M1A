// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb_bus;
  reg clk=0, resetn=0, halt_req=0, resume_req=0;
  wire halted, ibus_req, dbus_req, dbus_we;
  wire [31:0] ibus_addr, dbus_addr, dbus_wdata;
  wire [3:0] dbus_wstrb;
  integer ilat=6, delay_left=0;
  wire ibus_ready = !(dut.u_core.debug_halt_enter || delay_left>0);
  always #5 clk=~clk;
  always @(posedge clk) begin
    if (!resetn) delay_left <= 0;
    else if (dut.u_core.debug_halt_enter) delay_left <= ilat;
    else if (delay_left>0) delay_left <= delay_left-1;
  end
  cpu_m1_top dut(.clk(clk), .resetn(resetn), .reset_pc(32'h0), .trap(),
    .ibus_req(ibus_req), .ibus_addr(ibus_addr), .ibus_ready(ibus_ready), .ibus_rdata(32'h13),
    .dbus_req(dbus_req), .dbus_addr(dbus_addr), .dbus_we(dbus_we), .dbus_wstrb(dbus_wstrb),
    .dbus_wdata(dbus_wdata), .dbus_ready(1'b1), .dbus_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(halt_req), .dm_resume_req(resume_req), .dm_hart_halted(halted), .debug_mode(),
    .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  reg [31:0] saved_dpc;
  generate if (`M1A_FETCH_DECOUPLED == 0) begin : g_legacy
  initial begin
    if (!$value$plusargs("ILAT=%d",ilat)) ilat=6;
    repeat(4) @(negedge clk); resetn=1;
    repeat(12) @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(halted); @(negedge clk);
    if (!dut.mem_stall || !dut.i_busy) $fatal(1,"no outstanding delayed instruction request");
    saved_dpc=dut.u_core.dpc_o; resume_req=1;
    @(negedge clk); resume_req=0;
    while (dut.mem_stall) begin
      if (!halted) $fatal(1,"left debug with bus stalled");
      @(negedge clk);
    end
    #1;
    if (!dut.u_core.pc_redirect || dut.u_core.redirect_target !== saved_dpc)
      $fatal(1,"no redirect at bus release");
    @(negedge clk);
    if (halted || dut.u_core.if_pc !== saved_dpc) $fatal(1,"resume PC=%h expected=%h",dut.u_core.if_pc,saved_dpc);
    $display("PASS: delayed instruction bus resume ILAT=%0d",ilat); $finish;
  end
  end else begin : g_decoupled
  // Decoupled fetch: the wrapper never stalls the core for fetch, so the legacy state
  // (mem_stall with i_busy at resume) cannot occur. The same hazard is a fetch issued
  // before the halt whose delayed response arrives after resume: it must be dropped
  // and the first instruction executed after resume must come from dpc.
  initial begin
    if (!$value$plusargs("ILAT=%d",ilat)) ilat=6;
    repeat(4) @(negedge clk); resetn=1;
    repeat(12) @(negedge clk); halt_req=1;
    @(negedge clk); halt_req=0;
    wait(halted); @(negedge clk);
    if (!dut.g_fetch_adapt.u_fetch_adapt.busy) $fatal(1,"no outstanding delayed instruction request");
    saved_dpc=dut.u_core.dpc_o; resume_req=1;
    @(negedge clk); resume_req=0;
    while (!dut.u_core.if_ex_valid) @(negedge clk);
    if (halted || dut.u_core.if_ex_pc !== saved_dpc)
      $fatal(1,"resume PC=%h expected=%h",dut.u_core.if_ex_pc,saved_dpc);
    $display("PASS: delayed instruction bus resume ILAT=%0d (decoupled fetch)",ilat); $finish;
  end
  end endgenerate
  initial begin #10000; $fatal(1,"timeout"); end
endmodule

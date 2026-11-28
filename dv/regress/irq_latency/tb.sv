// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ps
module tb;
 reg clk=0, resetn=0, msip=0;
 always #5 clk=~clk;
 wire req, ready, dreq, dwe, trap;
 wire [31:0] addr, rdata, daddr, dwdata;
 wire [3:0] dwstrb;
 reg [31:0] mem[0:255];
 integer latency, irq_cycle, cycle=0, countdown=0, seen_irq=0, collisions=0, wrong=0;
 reg pending=0;
 reg [31:0] saved_addr;
 initial begin
   if (!$value$plusargs("latency=%d", latency)) latency=0;
   if (!$value$plusargs("irq=%d", irq_cycle)) irq_cycle=100;
   $readmemh("program.hex", mem);
   repeat(4) @(negedge clk); resetn=1;
 end
 assign ready = latency==0 ? req : pending && countdown==0;
 assign rdata = mem[(latency==0 ? addr : saved_addr) >> 2];
 cpu_m1_top dut(.reset_pc(32'h0), .clk(clk),.resetn(resetn),.trap(trap),.ibus_req(req),.ibus_addr(addr),.ibus_ready(ready),.ibus_rdata(rdata),
 .dbus_req(dreq),.dbus_addr(daddr),.dbus_we(dwe),.dbus_wstrb(dwstrb),.dbus_wdata(dwdata),.dbus_ready(1'b1),.dbus_rdata(32'b0),
 .irq_external_pulse(1'b0),.mtip(1'b0),.msip(msip),.meip(1'b0),.dm_halt_req(1'b0),.dm_resume_req(1'b0),.dm_hart_halted(),.debug_mode(),
 .dm_acc_en(1'b0),.dm_acc_write(1'b0),.dm_acc_regno(16'b0),.dm_acc_wdata(32'b0),.dm_acc_rdata(),.dm_acc_err(),.dbg_pc(),.dbg_instr(),.dbg_state());
 always @(posedge clk) if(resetn) begin
   cycle <= cycle + 1;
   if (cycle == irq_cycle) msip <= 1;
   if (dut.u_core.wb_take_irq && !dut.u_core.core_mem_stall) begin msip <= 0; seen_irq <= seen_irq+1; end
   if (latency != 0) begin
     if (!pending && req) begin pending<=1; saved_addr<=addr; countdown<=latency-1; end
     else if (pending && countdown>0) countdown<=countdown-1;
     else if (pending && ready) pending<=0;
   end
   if (dut.u_core.pc_redirect && dut.u_core.at_cross_boundary) begin
     collisions <= collisions+1;
     if (addr != dut.u_core.redirect_target) begin wrong <= wrong+1; $display("WRONG_REDIRECT cycle=%0d pc=%h target=%h addr=%h irq=%b",cycle,dut.u_core.if_pc,dut.u_core.redirect_target,addr,dut.u_core.wb_take_irq); end
   end
   if (dut.u_core.wb_take_sync_trap && !dut.u_core.core_mem_stall) begin
     $display("FAIL sync_trap cycle=%0d pc=%h insn=%h irq=%0d collisions=%0d",cycle,dut.u_core.ex_wb_pc_r,dut.u_core.ex_wb_instr_r,seen_irq,collisions); $finish;
   end
   if (cycle==600) begin
     if (seen_irq==1 && wrong==0 && dut.u_core.u_rfu.regs[8] == 1) $display("PASS irq=%0d collisions=%0d",seen_irq,collisions);
     else $display("FAIL irq=%0d collisions=%0d handler_count=%h",seen_irq,collisions,dut.u_core.u_rfu.regs[8]);
     $finish;
   end
 end
endmodule

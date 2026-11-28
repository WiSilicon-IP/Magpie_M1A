// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ps
module tb;
 reg clk=0, resetn=0, meip=0;
 always #5 clk=~clk;
 wire req, ready, dreq, dwe, trap;
 wire [31:0] addr,rdata,daddr,dwdata;
 wire [3:0] dwstrb;
 reg [31:0] mem[0:255];
 integer latency, irq_cycle, cycle=0, icount=0, dcount=0, asserted=-1;
 reg ipending=0, dpending=0; reg [31:0] saved_addr, saved_daddr;
 initial begin
   if (!$value$plusargs("latency=%d",latency)) latency=0;
   if (!$value$plusargs("irq=%d",irq_cycle)) irq_cycle=300;
   $readmemh("program.hex",mem);
   repeat(4) @(negedge clk); resetn=1;
 end
 assign ready = latency==0 ? req : ipending && icount==0;
 assign rdata = mem[(latency==0 ? addr : saved_addr) >> 2];
 wire dready = latency==0 ? dreq : dpending && dcount==0;
 wire [31:0] drdata = mem[(latency==0 ? daddr : saved_daddr) >> 2];
 cpu_m1_top dut(.reset_pc(32'h0), .clk(clk),.resetn(resetn),.trap(trap),.ibus_req(req),.ibus_addr(addr),.ibus_ready(ready),.ibus_rdata(rdata),
 .dbus_req(dreq),.dbus_addr(daddr),.dbus_we(dwe),.dbus_wstrb(dwstrb),.dbus_wdata(dwdata),.dbus_ready(dready),.dbus_rdata(drdata),
 .irq_external_pulse(1'b0),.mtip(1'b0),.msip(1'b0),.meip(meip),.dm_halt_req(1'b0),.dm_resume_req(1'b0),.dm_hart_halted(),.debug_mode(),
 .dm_acc_en(1'b0),.dm_acc_write(1'b0),.dm_acc_regno(16'b0),.dm_acc_wdata(32'b0),.dm_acc_rdata(),.dm_acc_err(),.dbg_pc(),.dbg_instr(),.dbg_state());
 always @(negedge clk) if(resetn && cycle==irq_cycle) begin meip=1; asserted=cycle; end
 always @(posedge clk) if(resetn) begin
   cycle <= cycle+1;
   if (latency!=0) begin
     if (!ipending && req) begin ipending<=1; saved_addr<=addr; icount<=latency-1; end
     else if (ipending && icount>0) icount<=icount-1;
     else if (ipending && ready) ipending<=0;
     if (!dpending && dreq) begin dpending<=1; saved_daddr<=daddr; dcount<=latency-1; end
     else if (dpending && dcount>0) dcount<=dcount-1;
     else if (dpending && dready) dpending<=0;
   end
   if (dut.u_core.wb_take_sync_trap && !dut.u_core.core_mem_stall) begin
     $display("RESULT ERROR sync_trap cycle=%0d pc=%h",cycle,dut.u_core.ex_wb_pc_r); $finish;
   end
   if (asserted>=0 && dut.u_core.ex_wb_valid_r && !dut.u_core.core_mem_stall && dut.u_core.ex_wb_pc_r==32'h100) begin
     $display("RESULT %s cycles=%0d",cycle-asserted>50 ? "SLOW" : "PASS",cycle-asserted); $finish;
   end
   if (cycle>=irq_cycle+1000) begin $display("RESULT TIMEOUT cycles=>1000"); $finish; end
 end
endmodule

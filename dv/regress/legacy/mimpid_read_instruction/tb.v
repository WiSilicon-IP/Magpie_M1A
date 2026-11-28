// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
`timescale 1ns/1ps
module tb;
reg clk=0, resetn=0, mtip=0; always #5 clk=~clk;
wire req, dreq, sleep; wire [31:0] addr; reg [31:0] mem[0:255];
cpu_m1_top dut(.clk(clk), .resetn(resetn), .reset_pc(32'h100), .core_wfi(sleep),
 .ibus_req(req), .ibus_addr(addr), .ibus_ready(1'b1), .ibus_rdata(mem[addr[9:2]]),
 .dbus_req(dreq), .dbus_ready(1'b1), .dbus_rdata(32'h0), .irq_external_pulse(1'b0),
 .mtip(mtip),.msip(1'b0),.meip(1'b0),.dm_halt_req(1'b0),.dm_resume_req(1'b0),
 .dm_acc_en(1'b0),.dm_acc_write(1'b0),.dm_acc_regno(16'b0),.dm_acc_wdata(32'b0));
integer i; initial begin
 for(i=0;i<256;i=i+1) mem[i]=32'h00000013;
 mem[64]=32'hf13021f3; mem[65]=32'h0000006f;
 #22 resetn=1; fork begin #5000 $fatal(1,"timeout sleep=%b pc=%h",sleep,dut.dbg_pc); end begin
 repeat(30) @(negedge clk);
 if(dut.u_core.u_rfu.regs[3] !== 32'h00010300) $fatal(1,"mimpid %h",dut.u_core.u_rfu.regs[3]);
 $display("LEGACY_TEST PASS mimpid_read_instruction"); $finish;
 end join
end
endmodule

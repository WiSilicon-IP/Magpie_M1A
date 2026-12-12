// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
`timescale 1ns/1ps
module tb;
reg clk=0, resetn=0, halt=0, resume=0, acc=0, acc_wr=0;
reg [15:0] regno=0; reg [31:0] wdata=0;
wire halted, sleep, req; wire [31:0] addr; reg [31:0] mem[0:255];
always #5 clk=~clk;
cpu_m1_top dut(.clk(clk), .resetn(resetn), .reset_pc(32'h100), .core_wfi(sleep),
 .ibus_req(req), .ibus_addr(addr), .ibus_ready(1'b1), .ibus_rdata(mem[addr[9:2]]),
 .dbus_ready(1'b1), .dbus_rdata(32'h0), .irq_external_pulse(1'b0),
 .mtip(1'b0),.msip(1'b0),.meip(1'b0),.dm_halt_req(halt),.dm_resume_req(resume),
 .dm_hart_halted(halted),.dm_acc_en(acc),.dm_acc_write(acc_wr),.dm_acc_regno(regno),.dm_acc_wdata(wdata));
task wr(input [15:0] n, input [31:0] d);
 begin @(negedge clk); regno=n; wdata=d; acc=1; acc_wr=1; @(negedge clk); acc=0; acc_wr=0; end
endtask
integer marker_retires=0;
always @(posedge clk) if (resetn && dut.u_core.wb_instr_retired && dut.u_core.ex_wb_pc_r == 32'h108) marker_retires = marker_retires + 1;
integer i; initial begin
 for(i=0;i<256;i=i+1) mem[i]=32'h00000013;
 mem[64]=32'h0000006f; mem[66]=32'h10500073; mem[67]=32'h0000006f;
 #22 resetn=1; halt=1;
 fork begin #5000 $fatal(1,"timeout"); end begin
 wait(halted); @(negedge clk); halt=0;
 wr(16'h07b1,32'h108); wr(16'h07b0,32'h4);
 @(negedge clk); resume=1; @(negedge clk); resume=0;
 wait(!halted); wait(halted);
 if(sleep || dut.u_core.u_csr.dpc_reg !== 32'h10c || dut.u_core.u_csr.dcsr_cause_reg !== 3'd4)
   $fatal(1,"step sleep=%b dpc=%h cause=%d",sleep,dut.u_core.u_csr.dpc_reg,dut.u_core.u_csr.dcsr_cause_reg);
 if(marker_retires != 1) $fatal(1,"step marker retires=%0d",marker_retires);
 $display("LEGACY_TEST PASS wfi_step_nop"); $finish;
 end join
end
always @(posedge clk) if (resetn && sleep) $fatal(1,"stepping WFI slept");
endmodule

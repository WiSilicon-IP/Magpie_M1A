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
integer wfi_retires=0;
always @(posedge clk) if (resetn && dut.u_core.wb_instr_retired && dut.u_core.ex_wb_instr_r == 32'h10500073) wfi_retires = wfi_retires + 1;
integer marker_retires=0;
always @(posedge clk) if (resetn && dut.u_core.wb_instr_retired && dut.u_core.ex_wb_pc_r == 32'h180) marker_retires = marker_retires + 1;
integer i; reg [63:0] retired_at_sleep; initial begin
 for(i=0;i<256;i=i+1) mem[i]=32'h00000013;
 mem[64]=32'h08000093; mem[65]=32'h30409073; mem[66]=32'h18000093; mem[67]=32'h30509073;
 mem[68]=32'h00800093; mem[69]=32'h3000a073; mem[70]=32'h10500073;
 mem[71]=32'h00500113; mem[72]=32'h0000006f;
 mem[96]=32'h00700193; mem[97]=32'h0000006f;
 #22 resetn=1; fork begin #5000 $fatal(1,"timeout sleep=%b pc=%h",sleep,dut.dbg_pc); end begin
 wait(sleep); retired_at_sleep=dut.u_core.u_csr.instret_cnt; repeat(5) begin @(negedge clk); if(req || dreq) $fatal(1,"bus busy"); if(dut.u_core.u_csr.instret_cnt !== retired_at_sleep) $fatal(1,"retired during WFI"); end
 if(wfi_retires != 1) $fatal(1,"WFI retires=%0d",wfi_retires);
 mtip=1; #1; if(sleep) $fatal(1,"wake not combinational");
 repeat(30) @(negedge clk);
 if(dut.u_core.u_rfu.regs[3] !== 7 || dut.u_core.u_csr.mepc_reg !== 32'h11c || dut.u_core.u_csr.mtval_reg !== 0) $fatal(1,"handler x3=%h mepc=%h",dut.u_core.u_rfu.regs[3],dut.u_core.u_csr.mepc_reg);
 if(marker_retires != 1) $fatal(1,"redirect marker retires=%0d",marker_retires);
 $display("LEGACY_TEST PASS wfi_wake_mie1"); $finish;
 end join
end
endmodule

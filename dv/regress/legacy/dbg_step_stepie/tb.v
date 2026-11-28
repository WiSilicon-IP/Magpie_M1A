// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb;
 reg clk=0, resetn=0, halt_req=0, resume_req=0, acc_en=0, irq=0;
 reg [15:0] regno=0; reg [31:0] wdata=0;
 wire [31:0] iaddr; wire ien, halted; reg [31:0] idata=32'h13;
 always #5 clk=~clk;
 always @(posedge clk) if (ien) idata <= 32'h00000013;
 core dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(1'b0),
 .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
 .d_mem_valid(), .d_mem_addr(), .d_mem_wdata(), .d_mem_wstrb(), .d_mem_rdata(32'b0),
 .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(irq),
 .dm_halt_req(halt_req), .dm_resume_req(resume_req), .dm_hart_halted(halted), .debug_mode_o(),
 .dm_acc_en(acc_en), .dm_acc_write(1'b1), .dm_acc_regno(regno), .dm_acc_wdata(wdata),
 .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
 task wr(input [15:0] a, input [31:0] v); begin
 @(negedge clk); regno=a; wdata=v; acc_en=1;
 @(negedge clk); acc_en=0;
 end endtask
 task scenario(input bit stepie); begin
 @(negedge clk); resetn=0; irq=0; halt_req=0; resume_req=0;
 repeat(4) @(negedge clk); resetn=1;
 repeat(3) @(negedge clk); halt_req=1;
 @(negedge clk); halt_req=0; wait(halted);
 wr(16'h305,32'h100); wr(16'h304,32'h800); wr(16'h300,32'h8);
 wr(16'h7b1,32'h40); wr(16'h7b0,stepie ? 32'h804 : 32'h4);
 @(negedge clk); irq=1; resume_req=1;
 @(negedge clk); resume_req=0;
 wait(!halted); wait(halted); #1;
 if (dut.u_csr.dcsr_cause_reg !== 4 || dut.dpc_o !== (stepie ? 32'h104 : 32'h44))
   $fatal(1,"stepie=%b cause=%h dpc=%h",stepie,dut.u_csr.dcsr_cause_reg,dut.dpc_o);
 if (!stepie && dut.u_csr.mcause_reg !== 0) $fatal(1,"interrupt taken during step");
 end endtask
 initial begin scenario(0); scenario(1); $display("PASS: stepie interrupt masking"); $finish; end
 initial begin #10000; $fatal(1,"timeout"); end
endmodule

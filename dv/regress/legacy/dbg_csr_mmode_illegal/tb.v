// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb;
 reg clk=0, resetn=0, halt_req=0, acc_en=0, acc_write=0;
 reg [15:0] regno=0; reg [31:0] wdata=0, instruction=0;
 wire [31:0] iaddr,rdata; wire ien,halted,err; reg [31:0] idata=32'h13;
 integer a, op, n;
 always #5 clk=~clk;
 always @(posedge clk) if (ien) idata <= iaddr==0 ? instruction : 32'h13;
 core dut(.clk(clk),.resetn(resetn),.trap(),.mem_stall(1'b0),
 .i_mem_addr(iaddr),.i_mem_en(ien),.i_mem_rdata(idata),
 .d_mem_valid(),.d_mem_addr(),.d_mem_wdata(),.d_mem_wstrb(),.d_mem_rdata(32'b0),
 .irq_external_pulse(1'b0),.mtip(1'b0),.msip(1'b0),.meip(1'b0),
 .dm_halt_req(halt_req),.dm_resume_req(1'b0),.dm_hart_halted(halted),.debug_mode_o(),
 .dm_acc_en(acc_en),.dm_acc_write(acc_write),.dm_acc_regno(regno),.dm_acc_wdata(wdata),
 .dm_acc_rdata(rdata),.dm_acc_err(err),.dbg_pc(),.dbg_instr(),.dbg_state());
 initial begin
 for(a=12'h7b0;a<=12'h7b3;a=a+1) for(op=0;op<2;op=op+1) begin
 @(negedge clk); resetn=0; instruction={a[11:0],5'd0,(op ? 3'b001 : 3'b010),5'd1,7'h73};
 repeat(4) @(negedge clk); resetn=1; n=0;
 while (!dut.wb_take_sync_trap && n<30) begin @(negedge clk); n=n+1; end
 if(n==30 || dut.wb_trap_cause!==2 || dut.wb_trap_mtval!==instruction) $fatal(1,"illegal a=%h op=%d",a,op);
 @(posedge clk); #1;
 if(dut.u_csr.mcause_reg!==2 || dut.u_csr.mtval_reg!==instruction) $fatal(1,"trap CSRs a=%h op=%d",a,op);
 end
 @(negedge clk); resetn=0; instruction=32'h13; repeat(4) @(negedge clk); resetn=1;
 repeat(3) @(negedge clk); halt_req=1; @(negedge clk); halt_req=0; wait(halted);
 for(a=12'h7b0;a<=12'h7b3;a=a+1) begin
 @(negedge clk); regno=a; wdata=(a==12'h7b0) ? 32'h8804 : 32'h12345678; acc_write=1; acc_en=1;
 @(negedge clk); acc_write=0; #1;
 if(err || (a==12'h7b0 ? ((rdata & 32'h8804)!==32'h8804) : (rdata!==32'h12345678))) $fatal(1,"abstract %h=%h err=%b",a,rdata,err);
 acc_en=0;
 end
 $display("PASS: debug CSRs require Debug Mode and abstract access works"); $finish;
 end
 initial begin #10000; $fatal(1,"timeout"); end
endmodule

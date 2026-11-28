// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ps
module tb;
reg clk=0, resetn=0, mtip=0, halt=0, d_wait=0;
always #5 clk=~clk;
wire ien, sleep, halted; wire [31:0] iaddr;
reg [31:0] idata=32'h13, mem[0:255];
always @(posedge clk) if (ien) idata <= mem[iaddr[9:2]];
core #(.USE_RESET_PC_PIN(1)) dut(.clk(clk), .resetn(resetn), .reset_pc(32'h100),
 .core_wfi(sleep), .mem_stall(d_wait), .i_mem_en(ien), .i_mem_addr(iaddr), .i_mem_rdata(idata),
 .d_mem_rdata(32'b0), .irq_external_pulse(1'b0), .mtip(mtip), .msip(1'b0), .meip(1'b0),
 .dm_halt_req(halt), .dm_resume_req(1'b0), .dm_hart_halted(halted),
 .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0));
integer n, mode=0, wfi_retires=0; reg [63:0] at_sleep, before_wfi; reg sleep_lost=0;
always @(posedge clk) if (resetn && dut.wb_instr_retired && dut.ex_wb_instr_r == 32'h10500073) begin
 before_wfi = dut.u_csr.instret_cnt;
 wfi_retires = wfi_retires+1;
 #1; if (dut.u_csr.instret_cnt !== before_wfi + 64'd1) $fatal(1,"WFI did not increment minstret");
end
initial begin
 if (!$value$plusargs("mode=%d",mode)) $fatal(1,"missing mode");
 for(n=0;n<256;n=n+1) mem[n]=32'h00000013;
 mem[64]=32'h08000093; mem[65]=32'h30409073; mem[66]=32'h18000093; mem[67]=32'h30509073;
 mem[68]=32'h00800093; mem[69]=(mode==1 ? 32'h3000a073 : 32'h00000013);
 mem[70]=32'h10500073; mem[71]=32'h00500113; mem[72]=32'h0000006f;
 mem[96]=32'h00700193; mem[97]=32'h0000006f;
 #22 resetn=1;
 wait(sleep); @(negedge clk); at_sleep=dut.u_csr.instret_cnt;
 if(wfi_retires != 1) $fatal(1,"entry WFI retires=%0d",wfi_retires);
 // Model an independently imposed D-port wait on the core's stall interface.
 d_wait=1; if(mode==2) halt=1; else mtip=1;
 #1; if(sleep !== 0) $fatal(1,"clock gate did not see pending wake");
 repeat(4) begin
  @(negedge clk); if(!dut.wfi_sleep) sleep_lost=1;
  if(dut.u_csr.instret_cnt !== at_sleep) $fatal(1,"retired during stall");
  if(mode==2) halt=0; // A one-cycle halt request must remain pending.
  #1; if(sleep) $fatal(1,"clock gated with wake pending");
 end
 d_wait=0;
 repeat(30) @(negedge clk);
 if(wfi_retires != 1) $fatal(1,"WFI retired %0d times mode=%0d",wfi_retires,mode);
 if(sleep_lost) $fatal(1,"sleep lost while stalled mode=%0d",mode);
 if(dut.wfi_sleep) $fatal(1,"re-entered sleep mode=%0d",mode);
 if(mode==1 && (dut.u_csr.mepc_reg !== 32'h11c || dut.u_rfu.regs[3] !== 7)) $fatal(1,"irq mepc=%h x3=%h",dut.u_csr.mepc_reg,dut.u_rfu.regs[3]);
 if(mode==0 && dut.u_rfu.regs[2] !== 5) $fatal(1,"MIE=0 next instruction x2=%h",dut.u_rfu.regs[2]);
 if(mode==2 && (!halted || dut.u_csr.dpc_reg !== 32'h11c || dut.u_csr.dcsr_cause_reg !== 3)) $fatal(1,"debug halted=%b dpc=%h dcsr=%h",halted,dut.u_csr.dpc_reg,dut.u_csr.dcsr_cause_reg);
 $display("CASE PASS mode=%0d",mode); $finish;
end
initial begin #5000; $fatal(1,"timeout mode=%0d",mode); end
endmodule

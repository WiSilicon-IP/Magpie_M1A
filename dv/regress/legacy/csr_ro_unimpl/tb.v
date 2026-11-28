// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb #(parameter PMP_ENTRIES=0);
  reg clk=0, resetn=0;
  wire [31:0] iaddr;
  wire ien;
  reg [31:0] idata=32'h13, instruction;
  integer addr, op, n, checked;
  reg expected_illegal;
  always #5 clk=~clk;
  always @(posedge clk) if (ien) idata <= iaddr == 0 ? instruction : 32'h13;
  core #(.PMP_ENTRIES(PMP_ENTRIES)) dut(.clk(clk), .resetn(resetn), .trap(), .mem_stall(1'b0),
    .i_mem_addr(iaddr), .i_mem_en(ien), .i_mem_rdata(idata),
    .d_mem_valid(), .d_mem_addr(), .d_mem_wdata(), .d_mem_wstrb(), .d_mem_rdata(32'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .dm_halt_req(1'b0), .dm_resume_req(1'b0), .dm_hart_halted(), .debug_mode_o(),
    .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0),
    .dm_acc_rdata(), .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state());
  function implemented(input [11:0] a);
    begin
      case (a)
        12'h300,12'h301,12'h304,12'h305,12'h310,12'h320,
        12'h340,12'h341,12'h342,12'h343,12'h344,
        12'h7a0,12'h7a1,12'h7a2,12'h7a3,12'h7a4,
        12'hb00,12'hb02,12'hb80,12'hb82,12'hc00,12'hc02,12'hc80,12'hc82,
        12'hf11,12'hf12,12'hf13,12'hf14,12'hf15: implemented=1;
        default: implemented=(a>=12'h323 && a<=12'h33f) ||
          (a>=12'hb03 && a<=12'hb1f) || (a>=12'hb83 && a<=12'hb9f) ||
          (a>=12'h3a0 && a<=12'h3af) || (a>=12'h3b0 && a<=12'h3ef);
      endcase
    end
  endfunction
  initial begin
    checked=0;
    for (addr=0;addr<4096;addr=addr+1) begin
      for (op=0;op<6;op=op+1) begin
        @(negedge clk); resetn=0;
        case (op)
          0: instruction={addr[11:0],5'd0,3'b010,5'd1,7'h73}; // read
          1: instruction={addr[11:0],5'd0,3'b001,5'd1,7'h73}; // csrrw
          2: instruction={addr[11:0],5'd2,3'b010,5'd1,7'h73}; // csrrs with x2=0
          3: instruction={addr[11:0],5'd2,3'b011,5'd1,7'h73}; // csrrc with x2=0
          4: instruction={addr[11:0],5'd1,3'b110,5'd1,7'h73}; // csrrsi
          5: instruction={addr[11:0],5'd1,3'b111,5'd1,7'h73}; // csrrci
        endcase
        expected_illegal=!implemented(addr[11:0]) || (op!=0 && addr[11:10]==2'b11);
        repeat(3) @(negedge clk);
        resetn=1;
        n=0;
        while (!(dut.ex_wb_valid_r && dut.ex_wb_pc_r==0) && n<30) begin
          @(negedge clk); n=n+1;
        end
        if (n==30 || dut.wb_take_sync_trap !== expected_illegal)
          $fatal(1,"addr=%03h op=%0d expected trap=%b got=%b",addr,op,expected_illegal,dut.wb_take_sync_trap);
        if (expected_illegal && (dut.wb_trap_cause!==32'd2 || dut.wb_trap_mtval!==instruction))
          $fatal(1,"addr=%03h cause=%h mtval=%h instr=%h",addr,dut.wb_trap_cause,dut.wb_trap_mtval,instruction);
        checked=checked+1;
      end
    end
    $display("PASS: %0d CSR access forms checked",checked); $finish;
  end
  initial begin #6000000; $fatal(1,"timeout"); end
endmodule

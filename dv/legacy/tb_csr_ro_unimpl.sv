// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb_csr_ro_unimpl #(parameter PMP_ENTRIES=0);
  reg clk=0, resetn=0;
  wire [31:0] iaddr;
  wire ien;
  reg [31:0] idata=32'h13, instruction;
  integer addr, op, n, checked;
  reg expected_illegal;
  always #5 clk=~clk;
  reg i_rvalid = 0;
  wire committed, trapped;
  wire [31:0] commit_pc, trap_pc, cause, commit_data;
  always @(posedge clk) begin
    i_rvalid <= resetn && ien;
    if (resetn && ien) idata <= iaddr == 0 ? instruction : 32'h13;
  end
  core #(.PMP_ENTRIES(PMP_ENTRIES)) dut (
    .clk(clk), .resetn(resetn), .i_addr(iaddr), .i_req(ien), .i_gnt(resetn),
    .i_rvalid(i_rvalid), .i_rdata(idata), .i_err(1'b0),
    .d_gnt(1'b0), .d_rvalid(1'b0), .d_rdata(32'b0), .d_err(1'b0),
    .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
    .c_valid(committed), .c_pc(commit_pc), .c_wdata(commit_data),
    .t_valid(trapped), .t_pc(trap_pc), .t_cause(cause)
  );
  function implemented(input [11:0] a);
    begin
      case (a)
        12'h300,12'h301,12'h304,12'h305,12'h310,12'h320,
        12'h340,12'h341,12'h342,12'h343,12'h344,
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
        while (!((committed && commit_pc == 0) || (trapped && trap_pc == 0)) && n<30) begin
          @(negedge clk); n=n+1;
        end
        if (n==30 || trapped !== expected_illegal)
          $fatal(1,"addr=%03h op=%0d expected trap=%b got=%b",addr,op,expected_illegal,trapped);
        if (expected_illegal && (cause!==32'd2 || dut.trap_mtval!==instruction))
          $fatal(1,"addr=%03h cause=%h mtval=%h instr=%h",addr,cause,dut.trap_mtval,instruction);
        if (!expected_illegal && ((addr >= 'h3a0 && addr <= 'h3af) ||
                                (addr >= 'h3b0 && addr <= 'h3ef)) && commit_data !== 0)
          $fatal(1, "PMP reset readback addr=%03h op=%0d data=%h", addr, op, commit_data);
        checked=checked+1;
      end
    end
    $display("PASS: %0d CSR access forms checked",checked); $finish;
  end
  initial begin #6000000; $fatal(1,"timeout"); end
endmodule

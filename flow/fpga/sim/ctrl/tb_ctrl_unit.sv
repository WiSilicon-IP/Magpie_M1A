// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ps
module tb_ctrl_unit;
reg clk=0, rst_n=0, serial_in=1;
always #10 clk=~clk;
`include "axi_bfm.svh"
wire run, selftest, serial_out;
reg pass=0, fail=0, trap=0; reg [2:0] cause=0;
magpie_pynq_ctrl #(.FIFO_BYTES(4)) dut (.clk(clk),.rst_n(rst_n),
.s_axi_awaddr(awaddr),.s_axi_awvalid(awvalid),.s_axi_awready(awready),.s_axi_wdata(wdata),.s_axi_wstrb(wstrb),.s_axi_wvalid(wvalid),.s_axi_wready(wready),.s_axi_bresp(bresp),.s_axi_bvalid(bvalid),.s_axi_bready(bready),.s_axi_araddr(araddr),.s_axi_arvalid(arvalid),.s_axi_arready(arready),.s_axi_rdata(rdata),.s_axi_rresp(rresp),.s_axi_rvalid(rvalid),.s_axi_rready(rready),.soc_run(run),.selftest(selftest),.soc_uart_tx(serial_in),.soc_uart_rx(serial_out),.fw_pass(pass),.fw_fail(fail),.trap(trap),.rst_cause(cause));
task automatic expect_reg(input [11:0] a,input [31:0] expected); reg [31:0] v; begin axi_read(a,v,3); if(v !== expected) $fatal(1,"addr %h got %h expected %h",a,v,expected); end endtask
task automatic send_byte(input [7:0] b,input integer clocks); integer i; begin @(negedge clk); serial_in=0; repeat(clocks) @(negedge clk); for(i=0;i<8;i=i+1) begin serial_in=b[i]; repeat(clocks) @(negedge clk); end serial_in=1; repeat(clocks) @(negedge clk); end endtask
reg [31:0] v,first; reg [2:0] saved_rp; integer i; time start_time;
initial begin
 repeat(10) @(negedge clk); rst_n=1; repeat(8) @(negedge clk);
 expect_reg(0,32'h4d475059); expect_reg(4,2); expect_reg('h18,50000000); expect_reg('h1c,0); saved_rp=dut.rp; expect_reg('hc,0); expect_reg('hc,0); if(dut.rp !== saved_rp) $fatal(1,"empty read moved pointer"); expect_reg('h10,0);
 pass=1; fail=1; trap=1; cause=5; expect_reg(8,47); pass=0; fail=0; trap=0; cause=0;
 axi_write(4,0,0,5,5); expect_reg(4,0); axi_write(4,3,5,0,5); expect_reg(4,3); repeat(30) @(negedge clk); axi_read('h1c,first,0); repeat(40) @(negedge clk); axi_read('h1c,v,0); if(v<=first || first==0) $fatal(1,"cycles not counting");
 axi_write(4,2,0,0,0); axi_read('h1c,first,0); repeat(20) @(negedge clk); expect_reg('h1c,first); axi_write(4,3,0,0,0); axi_read('h1c,v,0); if(v>=first) $fatal(1,"cycles not restarted");
 @(negedge clk); serial_in=0; repeat(100) @(negedge clk); serial_in=1; repeat(500) @(negedge clk); expect_reg('h10,0);
 send_byte(8'h77,434); axi_write(4,7,0,0,0); expect_reg('h10,0); expect_reg('hc,0); send_byte(8'h55,425); send_byte(8'ha6,443); expect_reg('h10,2); expect_reg('hc,'h155); expect_reg('hc,'h1a6); expect_reg('hc,0); expect_reg('h10,0);
 for(i=0;i<5;i=i+1) send_byte(8'h30+i,434); expect_reg('h10,4); expect_reg(8,'h100); for(i=0;i<4;i=i+1) expect_reg('hc,'h130+i); expect_reg('hc,0); axi_write(4,7,0,0,0); expect_reg(4,3); expect_reg(8,0); expect_reg('h10,0);
 fork
  begin axi_write('h14,8'ha5,0,0,0); axi_read(8,v,0); if(!v[9]) $fatal(1,"TX busy status"); axi_write('h14,8'h5a,0,0,0); end
  begin @(negedge serial_out); start_time=$time; repeat(217) @(posedge clk); if(serial_out!==0) $fatal(1,"TX start"); for(i=0;i<8;i=i+1) begin repeat(434) @(posedge clk); if(serial_out!==((8'ha5>>i)&1)) $fatal(1,"TX bit %0d",i); end repeat(434) @(posedge clk); if(serial_out!==1) $fatal(1,"TX stop"); wait(!dut.tx_busy); if (($time-start_time)<85930 || ($time-start_time)>87670) $fatal(1,"TX period"); repeat(500) @(posedge clk); if(serial_out!==1 || dut.tx_busy) $fatal(1,"busy write transmitted"); end
 join
 $display("UNIT PASS"); $finish;
end
initial begin #10000000; $fatal(1,"unit timeout"); end
endmodule

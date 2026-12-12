// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ps
module tb_ps_system;
reg clk=0, rst_n=0; always #10 clk=~clk;
`include "axi_bfm.svh"
wire run, selftest, soc_tx, cons_rx, fw_pass, fw_fail, trap; wire [2:0] cause;
magpie_pynq_ctrl dut (.clk(clk),.rst_n(rst_n),.s_axi_awaddr(awaddr),.s_axi_awvalid(awvalid),.s_axi_awready(awready),.s_axi_wdata(wdata),.s_axi_wstrb(wstrb),.s_axi_wvalid(wvalid),.s_axi_wready(wready),.s_axi_bresp(bresp),.s_axi_bvalid(bvalid),.s_axi_bready(bready),.s_axi_araddr(araddr),.s_axi_arvalid(arvalid),.s_axi_arready(arready),.s_axi_rdata(rdata),.s_axi_rresp(rresp),.s_axi_rvalid(rvalid),.s_axi_rready(rready),.soc_run(run),.selftest(selftest),.soc_uart_tx(soc_tx),.soc_uart_rx(cons_rx),.fw_pass(fw_pass),.fw_fail(fw_fail),.trap(trap),.rst_cause(cause));
magpie_fpga_core #(.ROM_HEX("rom")) core (.clk(clk),.rst_n(rst_n & run),.selftest(selftest),.uart_tx(soc_tx),.uart_rx(cons_rx),.gpio_in(32'b0),.gpio_o(),.gpio_oe(),.spi_sck_o(),.spi_sck_oe(),.spi_mosi_o(),.spi_mosi_oe(),.spi_cs_n_o(),.spi_cs_n_oe(),.spi_miso_pad(1'b1),.i2c_scl_pull(),.i2c_sda_pull(),.i2c_scl_pad(1'b1),.i2c_sda_pad(1'b1),.can_tx(),.can_rx_pad(1'b1),.trap(trap),.fw_pass(fw_pass),.fw_fail(fw_fail),.heartbeat(),.rst_cause(cause));
string name, target, line; reg [31:0] v, status; integer n, iter; bit got, wdt_seen;
task automatic do_run(input integer number);
 begin
  axi_write(4,6,0,0,0); repeat(100) @(negedge clk); axi_write(4,3,0,0,0);
  line=""; got=0; wdt_seen=0;
  for(iter=0; iter<500000 && !got; iter=iter+1) begin
   axi_read('hc,v,0);
   if(cause[1]) wdt_seen=1;
   if(v[8]) begin
    if(v[7:0]==10) begin $display("UART run=%0d %s",number,line); if(line==target) got=1; line=""; end
    else if(v[7:0]!=13) line={line,string'(v[7:0])};
   end
   if(fw_fail===1'b1) $fatal(1,"%s run %0d fw_fail",name,number);
  end
  if(!got) $fatal(1,"%s run %0d timeout pc=%h",name,number,core.dbg_pc);
  for(iter=0;iter<100000;iter=iter+1) begin axi_read(8,status,0); if(status[0]) break; if(status[1]) $fatal(1,"fw_fail status"); end
  if(!status[0]) $fatal(1,"fw_pass status timeout");
  if(name=="wdt_reset" && !wdt_seen) $fatal(1,"watchdog reset not observed");
  $display("SYSTEM PASS %s run=%0d status=%h",name,number,status);
 end
endtask
initial begin
 if(!$value$plusargs("test=%s",name)) $fatal(1,"missing test"); target={"[",name,"] PASS"};
 repeat(50) @(negedge clk); rst_n=1; do_run(1); if(name=="wdt_reset") do_run(2); $finish;
end
initial begin #400000000; $fatal(1,"system timeout"); end
endmodule

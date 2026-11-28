// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
reg [11:0] awaddr=0, araddr=0;
reg awvalid=0, wvalid=0, bready=0, arvalid=0, rready=0;
reg [31:0] wdata=0;
reg [3:0] wstrb=4'hf;
wire awready,wready,bvalid,arready,rvalid;
wire [1:0] bresp,rresp;
wire [31:0] rdata;
task automatic axi_write(input [11:0] addr, input [31:0] data, input integer aw_delay, input integer w_delay, input integer stall);
  fork
    begin repeat(aw_delay) @(negedge clk); @(negedge clk); awaddr=addr; awvalid=1; do @(posedge clk); while (!awready); @(negedge clk); awvalid=0; end
    begin repeat(w_delay) @(negedge clk); @(negedge clk); wdata=data; wstrb=4'hf; wvalid=1; do @(posedge clk); while (!wready); @(negedge clk); wvalid=0; end
  join
  wait(bvalid); repeat(stall) begin @(negedge clk); if (!bvalid || bresp !== 0) $fatal(1,"B response unstable"); end
  @(negedge clk); bready=1; @(posedge clk); if (bresp !== 0) $fatal(1,"BRESP"); @(negedge clk); bready=0;
endtask
task automatic axi_read(input [11:0] addr, output [31:0] data, input integer stall);
  @(negedge clk); araddr=addr; arvalid=1; do @(posedge clk); while (!arready); @(negedge clk); arvalid=0;
  wait(rvalid); data=rdata; repeat(stall) begin @(negedge clk); if (!rvalid || rdata !== data || rresp !== 0) $fatal(1,"R response unstable"); end
  @(negedge clk); rready=1; @(posedge clk); if (rresp !== 0) $fatal(1,"RRESP"); @(negedge clk); rready=0;
endtask

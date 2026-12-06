// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// All signals are simulator-driven; no protocol logic in this wrapper.
module tb_axi_loop(input wire clk,
 input wire [4:0] s_axi_awid, input wire [31:0] s_axi_awaddr,
 input wire [7:0] s_axi_awlen, input wire [2:0] s_axi_awsize,
 input wire [1:0] s_axi_awburst, input wire [2:0] s_axi_awprot,
 input wire s_axi_awvalid, s_axi_awready,
 input wire [31:0] s_axi_wdata, input wire [3:0] s_axi_wstrb,
 input wire s_axi_wlast, s_axi_wvalid, s_axi_wready,
 input wire [4:0] s_axi_bid, input wire [1:0] s_axi_bresp,
 input wire s_axi_bvalid, s_axi_bready,
 input wire [4:0] s_axi_arid, input wire [31:0] s_axi_araddr,
 input wire [7:0] s_axi_arlen, input wire [2:0] s_axi_arsize,
 input wire [1:0] s_axi_arburst, input wire [2:0] s_axi_arprot,
 input wire s_axi_arvalid, s_axi_arready,
 input wire [4:0] s_axi_rid, input wire [31:0] s_axi_rdata,
 input wire [1:0] s_axi_rresp, input wire s_axi_rlast, s_axi_rvalid, s_axi_rready);
endmodule

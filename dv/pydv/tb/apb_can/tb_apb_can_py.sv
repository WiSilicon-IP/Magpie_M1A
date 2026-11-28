// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module tb_apb_can_py (
  input wire pclk, presetn, pclken, psel, penable, pwrite,
  input wire [11:0] paddr,
  input wire [31:0] pwdata,
  input wire [3:0] pstrb,
  input wire [2:0] pprot,
  output wire pready, pslverr, irq_o,
  output wire [31:0] prdata,
  input wire bfm_tx, bfm_rx_force, bfm_rx_val,
  output wire can_tx_o, can_bus
);
  assign can_bus = can_tx_o & bfm_tx;
  apb_can dut (.pclk(pclk), .presetn(presetn), .pclken(pclken),
    .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
    .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot), .pready(pready),
    .prdata(prdata), .pslverr(pslverr), .irq_o(irq_o),
    .can_tx_o(can_tx_o), .can_rx_i(bfm_rx_force ? bfm_rx_val : can_bus));
endmodule

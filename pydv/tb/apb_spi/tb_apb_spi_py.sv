// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module tb_apb_spi_py (
  input wire pclk, presetn, pclken, psel, penable, pwrite,
  input wire [11:0] paddr,
  input wire [31:0] pwdata,
  input wire [3:0] pstrb,
  input wire [2:0] pprot,
  output wire pready, pslverr, irq_o,
  output wire [31:0] prdata,
  output wire sck_o, sck_oe, mosi_o, mosi_oe, miso_o, miso_oe,
  output wire [3:0] cs_n_o,
  output wire cs_n_oe,
  input wire sck_i, mosi_i, miso_i, cs_n_i
);
  apb_spi dut (.*);
endmodule

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module tb_apb_i2c_py (
 input wire pclk, presetn, pclken, psel, penable, pwrite,
 input wire [11:0] paddr,
 input wire [31:0] pwdata,
 input wire [3:0] pstrb,
 input wire [2:0] pprot,
 output wire pready, pslverr, irq_o,
 output wire [31:0] prdata,
 input wire bfm_scl_low, bfm_sda_low, bfm2_scl_low, bfm2_sda_low,
 output wire scl, sda, scl_o, scl_oe, sda_o, sda_oe, arb_lost_pulse, bus_busy_state,
 output wire [3:0] master_state, output wire [2:0] slave_state
);
 assign master_state = dut.u_core.mst;
 assign slave_state = dut.u_core.sst;
 assign arb_lost_pulse = dut.arb_set;
 assign bus_busy_state = dut.bus_busy;
 assign scl = ~(scl_oe | bfm_scl_low | bfm2_scl_low);
 assign sda = ~(sda_oe | bfm_sda_low | bfm2_sda_low);
 apb_i2c dut (.pclk(pclk), .presetn(presetn), .pclken(pclken),
   .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
   .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot), .pready(pready),
   .prdata(prdata), .pslverr(pslverr), .irq_o(irq_o),
   .scl_o(scl_o), .scl_oe(scl_oe), .scl_i(scl),
   .sda_o(sda_o), .sda_oe(sda_oe), .sda_i(sda));
endmodule

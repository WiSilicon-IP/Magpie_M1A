// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
`timescale 1ns/1ps
module tb_board_spi (
 input wire pclk, presetn, pclken, psel, penable, pwrite,
 input wire [11:0] paddr, input wire [31:0] pwdata,
 input wire [3:0] pstrb, input wire [2:0] pprot,
 output wire pready, pslverr, irq_o, output wire [31:0] prdata,
 output wire sck, mosi, miso, output wire [3:0] cs_n,
 input wire flush_checks, real_timing
);
 always @(posedge flush_checks) $fflush();
 wire sck_oe, mosi_oe, miso_o, miso_oe, cs_n_oe;
 wire flash_si; tri1 fast_so, real_so;
 wire flash_so = real_timing ? real_so : fast_so;
 tri1 wp_n, hold_n, real_wp_n, real_hold_n;
 assign flash_si = mosi;
 assign miso = flash_so;
 apb_spi dut (.pclk(pclk), .presetn(presetn), .pclken(pclken),
   .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
   .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot), .pready(pready),
   .prdata(prdata), .pslverr(pslverr), .irq_o(irq_o),
   .sck_o(sck), .sck_oe(sck_oe), .sck_i(1'b0),
   .mosi_o(mosi), .mosi_oe(mosi_oe), .mosi_i(1'b0),
   .miso_o(miso_o), .miso_oe(miso_oe), .miso_i(flash_so),
   .cs_n_o(cs_n), .cs_n_oe(cs_n_oe), .cs_n_i(1'b1));
 MX66U2G45G54 #(.A_MSB(17), .TOP_Add(262143), .Sector_MSB(5),
   .Block_MSB(1), .Block_NUM(4), .tVSL(1000), .tPP(5000),
   .tSE(20000), .tBE(30000)) flash (
   .SCLK(sck), .CS(cs_n[0] | real_timing), .SI(flash_si), .SO(fast_so),
   .SIO2(wp_n), .RESET(1'b1), .SIO3(hold_n));
 // A second selectable population uses the unmodified datasheet timing
 // defaults. Only one device is selected and connected to MISO at a time.
 MX66U2G45G54 #(.A_MSB(17), .TOP_Add(262143), .Sector_MSB(5),
   .Block_MSB(1), .Block_NUM(4)) flash_real (
   .SCLK(sck), .CS(cs_n[0] | ~real_timing), .SI(flash_si), .SO(real_so),
   .SIO2(real_wp_n), .RESET(1'b1), .SIO3(real_hold_n));
endmodule

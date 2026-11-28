// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
`timescale 1ns/1ps
module tb_board_i2c #(parameter DEVICE = 0) (
 input wire pclk, presetn, pclken, psel, penable, pwrite,
 input wire [11:0] paddr, input wire [31:0] pwdata,
 input wire [3:0] pstrb, input wire [2:0] pprot,
 output wire pready, pslverr, irq_o, output wire [31:0] prdata,
 input wire wp, flush_checks, output wire scl, sda
);
 always @(posedge flush_checks) $fflush();
 tri1 scl_bus, sda_bus;
 wire scl_o, scl_oe, sda_o, sda_oe;
 assign scl_bus = scl_oe ? 1'b0 : 1'bz;
 assign sda_bus = sda_oe ? 1'b0 : 1'bz;
 assign scl = scl_bus;
 assign sda = sda_bus;
 apb_i2c dut (.pclk(pclk), .presetn(presetn), .pclken(pclken),
   .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
   .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot), .pready(pready),
   .prdata(prdata), .pslverr(pslverr), .irq_o(irq_o),
   .scl_o(scl_o), .scl_oe(scl_oe), .scl_i(scl_bus),
   .sda_o(sda_o), .sda_oe(sda_oe), .sda_i(sda_bus));
`ifdef BOARD_ST
 M24XXX mem (.Ei(3'b010), .SDA(sda_bus), .SCL(scl_bus), .WC(wp), .VCC(1'b1));
`else
 generate if (DEVICE == 0) begin : aa
   M24AA01H mem (.A0(1'b0), .A1(1'b0), .A2(1'b0), .WP(wp), .SDA(sda_bus), .SCL(scl_bus), .RESET(1'b0));
 end else begin : lc
   M24LC01BH mem (.A0(1'b0), .A1(1'b0), .A2(1'b0), .WP(wp), .SDA(sda_bus), .SCL(scl_bus), .RESET(1'b0));
 end endgenerate
`endif
endmodule

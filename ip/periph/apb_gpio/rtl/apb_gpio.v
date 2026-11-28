// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// apb_gpio -- 32-pin APB4 GPIO, clean-room design.
//   Per-pin direction, atomic set/clear/toggle, 2-flop input synchronizer,
//   level (high/low) or edge (rising/falling/both) interrupts.
//   Register map: regs/apb_gpio.yaml (block generated into apb_gpio_regs.v).
// ---------------------------------------------------------------------------
`default_nettype none
module apb_gpio (
    input  wire        pclk,
    input  wire        presetn,
    input  wire        pclken,     // APB clock enable (PCLKEN); tie 1 if unused
    // APB4 slave
    input  wire        psel,
    input  wire        penable,
    input  wire        pwrite,
    input  wire [11:0] paddr,
    input  wire [31:0] pwdata,
    input  wire [3:0]  pstrb,
    input  wire [2:0]  pprot,      // accepted, not checked
    output wire [31:0] prdata,
    output wire        pready,
    output wire        pslverr,
    // pins
    input  wire [31:0] gpio_i,
    output wire [31:0] gpio_o,
    output wire [31:0] gpio_oe,
    // interrupt (active high, level)
    output wire        irq_o
);
    wire [31:0] din, dout, set_m, clr_m, tgl_m, ie, itype, ipol, iboth, is_q;
    reg  [31:0] din_d;
    wire [31:0] is_set;

    apb_gpio_regs u_regs (
        .pclk(pclk), .presetn(presetn), .pclken(pclken),
        .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
        .pwdata(pwdata), .pstrb(pstrb), .prdata(prdata), .pready(pready), .pslverr(pslverr),
        .din_val_i(din),
        .dout_val_q(dout),
        .dout_val_hwe(|{set_m, clr_m, tgl_m}),
        .dout_val_hwd(((dout | set_m) & ~clr_m) ^ tgl_m),
        .dout_set_val_pulse(set_m),
        .dout_clr_val_pulse(clr_m),
        .dout_tgl_val_pulse(tgl_m),
        .oe_val_q(gpio_oe),
        .ie_val_q(ie),
        .itype_val_q(itype),
        .ipol_val_q(ipol),
        .iboth_val_q(iboth),
        .is_val_q(is_q),
        .is_val_set(is_set)
    );

    magpie_sync2 #(.W(32)) u_sync (.clk(pclk), .rst_n(presetn), .d(gpio_i), .q(din));

    always @(posedge pclk or negedge presetn)
        if (!presetn) din_d <= 32'h0;
        else          din_d <= din;

    wire [31:0] rise  =  din & ~din_d;
    wire [31:0] fall  = ~din &  din_d;
    wire [31:0] edge_ev = (iboth & (rise | fall)) | (~iboth & ipol & rise) | (~iboth & ~ipol & fall);
    wire [31:0] lvl_ev  = ~(din ^ ipol);          // din == ipol
    assign is_set = (itype & edge_ev) | (~itype & lvl_ev);

    assign gpio_o = dout;
    assign irq_o  = |(is_q & ie);

endmodule
`default_nettype wire

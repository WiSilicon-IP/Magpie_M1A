// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// apb_timer -- dual 32-bit down-counter, APB4, clean-room design.
//   Per channel: 8-bit prescaler, periodic / one-shot / free-running modes,
//   expiry interrupt. dbg_halt_i freezes both channels.
//   Register map: regs/apb_timer.yaml (block generated into apb_timer_regs.v).
// ---------------------------------------------------------------------------
`default_nettype none
module apb_timer (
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
    // debug
    input  wire        dbg_halt_i, // 1 = freeze counters (CPU halted in debug)
    // interrupt (active high, level)
    output wire        irq_o
);
    wire [1:0]  load_wr;
    wire [31:0] load_q   [0:1];
    wire [31:0] value    [0:1];
    wire [7:0]  presc    [0:1];
    wire [1:0]  ie, en, is_q, exp_ev, en_hwe;
    wire [1:0]  mode     [0:1];

    apb_timer_regs u_regs (
        .pclk(pclk), .presetn(presetn), .pclken(pclken),
        .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
        .pwdata(pwdata), .pstrb(pstrb), .prdata(prdata), .pready(pready), .pslverr(pslverr),
        .ch_load0_wr(load_wr[0]), .ch_load0_val_q(load_q[0]),
        .ch_load1_wr(load_wr[1]), .ch_load1_val_q(load_q[1]),
        .ch_value0_val_i(value[0]), .ch_value1_val_i(value[1]),
        .ch_ctrl0_presc_q(presc[0]), .ch_ctrl0_ie_q(ie[0]), .ch_ctrl0_mode_q(mode[0]),
        .ch_ctrl0_en_q(en[0]), .ch_ctrl0_en_hwe(en_hwe[0]), .ch_ctrl0_en_hwd(1'b0),
        .ch_ctrl1_presc_q(presc[1]), .ch_ctrl1_ie_q(ie[1]), .ch_ctrl1_mode_q(mode[1]),
        .ch_ctrl1_en_q(en[1]), .ch_ctrl1_en_hwe(en_hwe[1]), .ch_ctrl1_en_hwd(1'b0),
        .ch_is0_exp_q(is_q[0]), .ch_is0_exp_set(exp_ev[0]),
        .ch_is1_exp_q(is_q[1]), .ch_is1_exp_set(exp_ev[1])
    );

    // value loaded into the counter on a CH_LOAD write = the byte-merged LOAD
    // register value (same PSTRB merge the register block applies)
    wire [31:0] bmask = {{8{pstrb[3]}}, {8{pstrb[2]}}, {8{pstrb[1]}}, {8{pstrb[0]}}};

    genvar c;
    generate for (c = 0; c < 2; c = c + 1) begin : g_ch
        apb_timer_ch u_ch (
            .clk(pclk), .rst_n(presetn),
            .load_wr(load_wr[c]), .load_val((load_q[c] & ~bmask) | (pwdata & bmask)), .reload(load_q[c]),
            .en(en[c]), .halt(dbg_halt_i), .mode(mode[c]), .presc(presc[c]),
            .value(value[c]), .expire(exp_ev[c]), .en_clr(en_hwe[c])
        );
    end endgenerate

    assign irq_o = |(is_q & ie);
endmodule

// one channel
module apb_timer_ch (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        load_wr,     // LOAD written this cycle (value on load_val)
    input  wire [31:0] load_val,
    input  wire [31:0] reload,      // stored LOAD
    input  wire        en,
    input  wire        halt,
    input  wire [1:0]  mode,
    input  wire [7:0]  presc,
    output reg  [31:0] value,
    output wire        expire,      // 1-cycle pulse when counter passes 0
    output wire        en_clr       // one-shot completion: clear CTRL.EN
);
    localparam [1:0] M_ONESHOT = 2'd1, M_FREERUN = 2'd2;
    reg  [7:0] pcnt;
    wire       tick = en & ~halt & (pcnt == presc);
    wire       at0  = (value == 32'h0);
    assign expire = tick & at0;
    assign en_clr = expire & (mode == M_ONESHOT);

    always @(posedge clk or negedge rst_n)
        if (!rst_n)                pcnt <= 8'h0;
        else if (load_wr || !en)   pcnt <= 8'h0;
        else if (!halt)            pcnt <= (pcnt == presc) ? 8'h0 : pcnt + 8'h1;

    always @(posedge clk or negedge rst_n)
        if (!rst_n)       value <= 32'h0;
        else if (load_wr) value <= load_val;
        else if (tick) begin
            if (!at0)                    value <= value - 32'h1;
            else if (mode == M_FREERUN)  value <= 32'hFFFF_FFFF;
            else if (mode == M_ONESHOT)  value <= 32'h0;
            else                         value <= reload;
        end
endmodule
`default_nettype wire

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// apb_wdt -- APB4 watchdog timer, clean-room design.
//   Two-stage timeout: 1st expiry sets IS.TO (+irq) and reloads; 2nd expiry
//   with IS.TO still set and CTRL.RSTEN=1 pulses wdt_rst_o for RST_CYCLES.
//   FEED key reloads; LOCK key protects LOAD/CTRL. dbg_halt_i pauses.
//   Register map: regs/apb_wdt.yaml (block generated into apb_wdt_regs.v).
// ---------------------------------------------------------------------------
`default_nettype none
module apb_wdt #(
    parameter integer RST_CYCLES = 16       // width of the wdt_rst_o pulse (1..255)
) (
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
    input  wire        dbg_halt_i,
    // outputs
    output wire        irq_o,      // active high, level
    output wire        wdt_rst_o   // active high reset request pulse
);
    localparam [31:0] FEED_KEY   = 32'hFEED_C0DE;
    localparam [31:0] UNLOCK_KEY = 32'hC0DE_5AFE;

    wire [31:0] load;
    wire [7:0]  presc;
    wire        rsten, ie, en;
    wire        feed_wr, lock_wr;
    wire [31:0] feed_key;
    wire [30:0] lock_key_hi;
    wire        is_to, is_bad;
    reg  [31:0] value;
    reg         locked;
    reg  [7:0]  pcnt;
    reg  [7:0]  rst_cnt;

    wire feed_ok  = feed_wr &  (feed_key == FEED_KEY);
    wire feed_bad = feed_wr & ~(feed_key == FEED_KEY);
    wire tick     = en & ~dbg_halt_i & (pcnt == presc);
    wire at0      = (value == 32'h0);
    wire expire   = tick & at0;
    wire to_set   = expire & ~is_to;
    wire rst_fire = expire &  is_to & rsten;

    apb_wdt_regs u_regs (
        .pclk(pclk), .presetn(presetn), .pclken(pclken),
        .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
        .pwdata(pwdata), .pstrb(pstrb), .prdata(prdata), .pready(pready), .pslverr(pslverr),
        .wprot_i(locked),
        .load_val_q(load),
        .value_val_i(value),
        .ctrl_presc_q(presc), .ctrl_rsten_q(rsten), .ctrl_ie_q(ie), .ctrl_en_q(en),
        .feed_wr(feed_wr), .feed_key_pulse(feed_key),
        .is_badfeed_q(is_bad), .is_badfeed_set(feed_bad),
        .is_to_q(is_to), .is_to_set(to_set),
        .lock_wr(lock_wr), .lock_key_pulse(lock_key_hi), .lock_locked_i(locked)
    );

    // lock: exact key (all four byte lanes) unlocks, any other write locks
    wire unlock = lock_wr && (pstrb == 4'hF) && ({lock_key_hi, pwdata[0]} == UNLOCK_KEY);
    always @(posedge pclk or negedge presetn)
        if (!presetn)     locked <= 1'b0;
        else if (lock_wr) locked <= ~unlock;

    always @(posedge pclk or negedge presetn)
        if (!presetn)                           pcnt <= 8'h0;
        else if (!en || feed_ok)                pcnt <= 8'h0;
        else if (!dbg_halt_i)                   pcnt <= (pcnt == presc) ? 8'h0 : pcnt + 8'h1;

    // While disabled VALUE follows LOAD, so counting starts from LOAD on the
    // first enabled cycle: first timeout = (LOAD+1)*(PRESC+1) PCLK after the
    // CTRL.EN write (same as every later period and every FEED).
    always @(posedge pclk or negedge presetn)
        if (!presetn)                 value <= 32'hFFFF_FFFF;   // = LOAD reset value
        else if (!en || feed_ok)      value <= load;
        else if (tick)                value <= at0 ? load : value - 32'h1;

    // reset request pulse
    always @(posedge pclk or negedge presetn)
        if (!presetn)            rst_cnt <= 8'h0;
        else if (rst_fire)       rst_cnt <= RST_CYCLES[7:0];
        else if (rst_cnt != 0)   rst_cnt <= rst_cnt - 8'h1;
    assign wdt_rst_o = (rst_cnt != 8'h0);

    assign irq_o = is_to & ie;
endmodule
`default_nettype wire

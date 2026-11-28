// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// soc_rstgen.v -- system reset generator with reset-cause capture
// -----------------------------------------------------------------------------
// * por_n   : external power-on / pin reset (async assert, sync release)
// * wdt_req : watchdog reset request (pulse from apb_wdt.wdt_rst_o)
// * dbg_req : debug-module ndmreset (level while the debugger holds it)
// * safety_req : safety error reset request (lockstep mismatch / uncorrectable ECC)
// POR asserts reset asynchronously. A watchdog or debug request is sampled on
// a rising clock edge and asserts sys_rst_n then; keep each request high through
// an edge. Reset stays low for HOLD cycles after the last sampled request,
// then releases synchronously. The WDT itself is
// reset by sys_rst_n, so its request pulse ends early; the stretcher makes the
// system reset length independent of that.
// rst_cause is reset only by por_n, so firmware can read why it rebooted:
//   bit0 POR/pin, bit1 watchdog, bit2 debugger (ndmreset), bit3 safety error.
//   Write-1-to-clear via cause_clr (SoC control register).
// safety_flags (POR domain, sticky, W1C through safety_clr): bit0 lockstep
//   mismatch, bit1 uncorrectable memory error. They drive the dual-rail
//   safety_err_o pins and survive the system reset they cause.
// =============================================================================
module soc_rstgen #(
    parameter integer HOLD = 16
) (
    input  wire       clk,
    input  wire       por_n,
    input  wire       wdt_req,
    input  wire       dbg_req,
    input  wire       safety_req,    // one or more cycles; sampled like wdt_req
    input  wire [1:0] safety_evt,    // {mem uncorrectable, lockstep} event pulses/levels
    input  wire [3:0] cause_clr,
    input  wire [1:0] safety_clr,
    output wire       sys_rst_n,
    output wire       por_rst_n_o,   // POR-only reset (debug module domain)
    output reg  [3:0] rst_cause,
    output reg  [1:0] safety_flags,
    output wire [1:0] safety_err_o   // dual rail: 2'b01 = no error
);
    localparam integer CW = $clog2(HOLD + 1);

    // synchronised POR
    reg [1:0] por_sync;
    always @(posedge clk or negedge por_n) begin
        if (!por_n) por_sync <= 2'b00;
        else        por_sync <= {por_sync[0], 1'b1};
    end
    wire por_rst_n = por_sync[1];
    assign por_rst_n_o = por_rst_n;

    reg [CW-1:0] hold_cnt;
    reg          rst_q;          // 1 = system held in reset
    wire         req = wdt_req | dbg_req | safety_req;

    always @(posedge clk or negedge por_rst_n) begin
        if (!por_rst_n) begin
            hold_cnt <= HOLD[CW-1:0];
            rst_q    <= 1'b1;
        end else if (req) begin
            hold_cnt <= HOLD[CW-1:0];
            rst_q    <= 1'b1;
        end else if (hold_cnt != {CW{1'b0}}) begin
            hold_cnt <= hold_cnt - 1'b1;
        end else begin
            rst_q    <= 1'b0;
        end
    end

    // Registered only: wdt_req comes from a block that sys_rst_n itself resets, so a
    // combinational path from req to sys_rst_n would form an async-reset loop.
    assign sys_rst_n = por_rst_n & ~rst_q;

    always @(posedge clk or negedge por_rst_n) begin
        if (!por_rst_n) begin
            rst_cause <= 4'b0001;
        end else begin
            rst_cause <= (rst_cause & ~cause_clr) | {safety_req, dbg_req, wdt_req, 1'b0};
        end
    end

    // Sticky safety flags and the dual-rail error pins (two separate flops).
    reg err_p, ok_n;
    wire [1:0] flags_nxt = (safety_flags & ~safety_clr) | safety_evt;
    always @(posedge clk or negedge por_rst_n) begin
        if (!por_rst_n) begin
            safety_flags <= 2'b00;
            err_p        <= 1'b0;
            ok_n         <= 1'b1;
        end else begin
            safety_flags <= flags_nxt;
            err_p        <= |flags_nxt;
            ok_n         <= ~|flags_nxt;
        end
    end
    assign safety_err_o = {err_p, ok_n};
endmodule

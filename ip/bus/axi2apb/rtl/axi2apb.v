// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// axi2apb.v -- AXI4 slave to APB4 master bridge with PSEL decode
//              (Magpie_M1A v2 bus line, M3)
// -----------------------------------------------------------------------------
// AXI side : AXI4 slave, 32-bit data, INCR / WRAP / FIXED bursts (AxLEN<=255),
//            AxSIZE <= 2. AxLOCK/AxCACHE are not used (exclusive access is
//            answered with OKAY, which AXI allows).
// APB side : APB4 master (PPROT, PSTRB, PREADY, PSLVERR), NSLV select lines.
// Decode   : window BASE .. BASE + 2^WIN_BITS - 1, one 2^SLOT_BITS slot per
//            APB slave:  slot = ADDR[WIN_BITS-1:SLOT_BITS]
//            slot < NSLV -> PSEL[slot];  otherwise DECERR (no APB access).
//            Default: 0x1000_0000, 16 x 4 KB, 8 slaves (Magpie_M1A SoC v1)
//              0 UART 1 I2C 2 SPI 3 GPIO 4 TIMER 5 WDT 6 CAN 7 SYSCTL
// Bursts   : one APB transfer per AXI beat. An AXI burst never crosses 4 KB,
//            so it always stays in one slot.
// Response : write -> worst of all beats (DECERR > SLVERR > OKAY)
//            read  -> per beat (PSLVERR -> SLVERR)
// Ordering : one AXI transaction at a time; AW vs AR round-robin.
// Clocking : APB runs on the AXI clock. PCLKEN is the APB clock enable
//            (tie to 1'b1 for PCLK = ACLK). SETUP->ACCESS and the end of
//            ACCESS happen only on edges where PCLKEN = 1. Entry into SETUP
//            (PSEL rising, PADDR/PWRITE/PWDATA/PSTRB/PPROT updated) follows
//            the AXI handshake and may fall on a PCLKEN = 0 edge; seen from
//            the PCLKEN domain this is just a setup phase that started early.
//            APB slaves must qualify their transfer with the same PCLKEN
//            (PSEL & PENABLE & PREADY & PCLKEN) and count wait states only
//            on PCLKEN edges.
// PADDR    : word aligned ({ADDR[31:2], 2'b00}); byte lanes in PSTRB.
//            PSTRB = 0 for reads (APB4 rule).
// =============================================================================

`default_nettype none

module axi2apb #(
    parameter integer   IDW       = 5,
    parameter integer   AW        = 32,
    parameter integer   NSLV      = 8,
    parameter [AW-1:0]  BASE      = 32'h1000_0000,
    parameter integer   WIN_BITS  = 16,
    parameter integer   SLOT_BITS = 12,
    // derived -- do not override
    parameter integer   SLW       = (NSLV > 1) ? $clog2(NSLV) : 1
) (
    input  wire                 clk,
    input  wire                 rst_n,
    input  wire                 pclken,

    // ---------------- AXI4 slave ----------------
    input  wire [IDW-1:0]       s_axi_awid,
    input  wire [AW-1:0]        s_axi_awaddr,
    input  wire [7:0]           s_axi_awlen,
    input  wire [2:0]           s_axi_awsize,
    input  wire [1:0]           s_axi_awburst,
    input  wire [2:0]           s_axi_awprot,
    input  wire                 s_axi_awvalid,
    output wire                 s_axi_awready,
    input  wire [31:0]          s_axi_wdata,
    input  wire [3:0]           s_axi_wstrb,
    input  wire                 s_axi_wlast,
    input  wire                 s_axi_wvalid,
    output wire                 s_axi_wready,
    output wire [IDW-1:0]       s_axi_bid,
    output wire [1:0]           s_axi_bresp,
    output wire                 s_axi_bvalid,
    input  wire                 s_axi_bready,
    input  wire [IDW-1:0]       s_axi_arid,
    input  wire [AW-1:0]        s_axi_araddr,
    input  wire [7:0]           s_axi_arlen,
    input  wire [2:0]           s_axi_arsize,
    input  wire [1:0]           s_axi_arburst,
    input  wire [2:0]           s_axi_arprot,
    input  wire                 s_axi_arvalid,
    output wire                 s_axi_arready,
    output wire [IDW-1:0]       s_axi_rid,
    output wire [31:0]          s_axi_rdata,
    output wire [1:0]           s_axi_rresp,
    output wire                 s_axi_rlast,
    output wire                 s_axi_rvalid,
    input  wire                 s_axi_rready,

    // ---------------- APB4 master ----------------
    output wire [AW-1:0]        paddr,
    output wire [NSLV-1:0]      psel,
    output wire                 penable,
    output wire                 pwrite,
    output wire [31:0]          pwdata,
    output wire [3:0]           pstrb,
    output wire [2:0]           pprot,
    input  wire [NSLV*32-1:0]   prdata,
    input  wire [NSLV-1:0]      pready,
    input  wire [NSLV-1:0]      pslverr
);

    localparam [1:0] RESP_OKAY = 2'b00, RESP_SLVERR = 2'b10, RESP_DECERR = 2'b11;
    localparam [1:0] BURST_FIXED = 2'b00, BURST_INCR = 2'b01, BURST_WRAP = 2'b10;

    localparam [2:0] ST_IDLE   = 3'd0,
                     ST_WDATA  = 3'd1,   // wait for the W beat of this APB write
                     ST_SETUP  = 3'd2,   // APB setup phase
                     ST_ACCESS = 3'd3,   // APB access phase (wait PREADY)
                     ST_RRESP  = 3'd4,   // present R beat
                     ST_BRESP  = 3'd5,   // present B
                     ST_WDRAIN = 3'd6,   // DECERR write: swallow W beats
                     ST_RDERR  = 3'd7;   // DECERR read: return error beats

    reg  [2:0]     state;
    reg            is_wr;
    reg            last_wr;              // round-robin memory
    reg  [IDW-1:0] id_q;
    reg  [AW-1:0]  addr_q;
    reg  [7:0]     len_q, beat_q;
    reg  [2:0]     size_q;
    reg  [1:0]     burst_q;
    reg  [2:0]     prot_q;
    reg  [SLW-1:0] sel_q;
    reg  [31:0]    wdata_q, rdata_q;
    reg  [3:0]     wstrb_q;
    reg  [1:0]     resp_q;               // R: this beat; B: accumulated

    // ---------------- request selection ----------------
    wire pick_wr = s_axi_awvalid && (!s_axi_arvalid || !last_wr);
    wire pick_rd = s_axi_arvalid && !pick_wr;
    wire idle    = (state == ST_IDLE);

    assign s_axi_awready = idle && pick_wr;
    assign s_axi_arready = idle && pick_rd;

    wire [AW-1:0] hdr_addr = pick_wr ? s_axi_awaddr : s_axi_araddr;
    wire          in_win   = (hdr_addr[AW-1:WIN_BITS] == BASE[AW-1:WIN_BITS]);
    wire [WIN_BITS-SLOT_BITS-1:0] hdr_slot = hdr_addr[WIN_BITS-1:SLOT_BITS];
    wire          hdr_ok   = in_win && (hdr_slot < NSLV);

    // ---------------- next beat address (AXI burst rules) ----------------
    // Only the low 12 bits change (a burst never crosses 4 KB).
    wire [11:0] incr      = 12'd1 << size_q;
    wire [11:0] lo        = addr_q[11:0];
    wire [11:0] lo_align  = lo & ~(incr - 12'd1);
    wire [11:0] lo_inc    = lo_align + incr;
    wire [11:0] wrap_len  = incr * ({4'd0, len_q} + 12'd1);
    wire [11:0] wrap_mask = wrap_len - 12'd1;
    wire [11:0] lo_wrap   = (lo & ~wrap_mask) | (lo_inc & wrap_mask);
    wire [11:0] lo_next   = (burst_q == BURST_FIXED) ? lo :
                            (burst_q == BURST_WRAP)  ? lo_wrap : lo_inc;
    wire [AW-1:0] addr_next = {addr_q[AW-1:12], lo_next};

    wire last_beat = (beat_q == len_q);

    // ---------------- selected APB slave ----------------
    wire        sel_ready  = pready[sel_q];
    wire        sel_err    = pslverr[sel_q];
    wire [31:0] sel_rdata  = prdata[sel_q*32 +: 32];
    wire        apb_done   = (state == ST_ACCESS) && pclken && sel_ready;

    // ---------------- FSM ----------------
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state   <= ST_IDLE;
            is_wr   <= 1'b0;
            last_wr <= 1'b0;
            id_q    <= {IDW{1'b0}};
            addr_q  <= {AW{1'b0}};
            len_q   <= 8'd0;
            beat_q  <= 8'd0;
            size_q  <= 3'd0;
            burst_q <= 2'b00;
            prot_q  <= 3'd0;
            sel_q   <= {SLW{1'b0}};
            wdata_q <= 32'd0;
            wstrb_q <= 4'd0;
            rdata_q <= 32'd0;
            resp_q  <= RESP_OKAY;
        end else begin
            case (state)
            ST_IDLE: begin
                if (pick_wr || pick_rd) begin
                    is_wr   <= pick_wr;
                    last_wr <= pick_wr;
                    id_q    <= pick_wr ? s_axi_awid    : s_axi_arid;
                    addr_q  <= hdr_addr;
                    len_q   <= pick_wr ? s_axi_awlen   : s_axi_arlen;
                    size_q  <= pick_wr ? s_axi_awsize  : s_axi_arsize;
                    burst_q <= pick_wr ? s_axi_awburst : s_axi_arburst;
                    prot_q  <= pick_wr ? s_axi_awprot  : s_axi_arprot;
                    sel_q   <= hdr_slot[SLW-1:0];
                    beat_q  <= 8'd0;
                    rdata_q <= 32'd0;
                    resp_q  <= hdr_ok ? RESP_OKAY : RESP_DECERR;
                    if (pick_wr) state <= hdr_ok ? ST_WDATA : ST_WDRAIN;
                    else         state <= hdr_ok ? ST_SETUP : ST_RDERR;
                end
            end

            ST_WDATA: begin
                if (s_axi_wvalid) begin
                    wdata_q <= s_axi_wdata;
                    wstrb_q <= s_axi_wstrb;
                    state   <= ST_SETUP;
                end
            end

            ST_SETUP: begin
                if (pclken) state <= ST_ACCESS;
            end

            ST_ACCESS: begin
                if (apb_done) begin
                    if (is_wr) begin
                        if (sel_err) resp_q <= RESP_SLVERR;
                        if (last_beat) begin
                            state <= ST_BRESP;
                        end else begin
                            addr_q <= addr_next;
                            beat_q <= beat_q + 8'd1;
                            state  <= ST_WDATA;
                        end
                    end else begin
                        rdata_q <= sel_rdata;
                        resp_q  <= sel_err ? RESP_SLVERR : RESP_OKAY;
                        state   <= ST_RRESP;
                    end
                end
            end

            ST_RRESP: begin
                if (s_axi_rready) begin
                    if (last_beat) begin
                        state <= ST_IDLE;
                    end else begin
                        addr_q <= addr_next;
                        beat_q <= beat_q + 8'd1;
                        state  <= ST_SETUP;
                    end
                end
            end

            ST_BRESP: begin
                if (s_axi_bready) state <= ST_IDLE;
            end

            ST_WDRAIN: begin
                if (s_axi_wvalid) begin
                    if (last_beat) state  <= ST_BRESP;
                    else           beat_q <= beat_q + 8'd1;
                end
            end

            ST_RDERR: begin
                if (s_axi_rready) begin
                    if (last_beat) state  <= ST_IDLE;
                    else           beat_q <= beat_q + 8'd1;
                end
            end

            default: state <= ST_IDLE;
            endcase
        end
    end

    // ---------------- AXI outputs ----------------
    assign s_axi_wready = (state == ST_WDATA) || (state == ST_WDRAIN);
    assign s_axi_bvalid = (state == ST_BRESP);
    assign s_axi_bid    = id_q;
    assign s_axi_bresp  = resp_q;
    assign s_axi_rvalid = (state == ST_RRESP) || (state == ST_RDERR);
    assign s_axi_rid    = id_q;
    assign s_axi_rdata  = rdata_q;
    assign s_axi_rresp  = (state == ST_RDERR) ? RESP_DECERR : resp_q;
    assign s_axi_rlast  = last_beat;

    // s_axi_wlast is intentionally unused: the beat count comes from AWLEN.
    // An AXI protocol checker flags WLAST mismatches.

    // ---------------- APB outputs ----------------
    wire apb_act = (state == ST_SETUP) || (state == ST_ACCESS);

    genvar i;
    generate
        for (i = 0; i < NSLV; i = i + 1) begin : g_psel
            assign psel[i] = apb_act && (sel_q == i);
        end
    endgenerate

    assign penable = (state == ST_ACCESS);
    assign paddr   = {addr_q[AW-1:2], 2'b00};
    assign pwrite  = is_wr;
    assign pwdata  = wdata_q;
    assign pstrb   = is_wr ? wstrb_q : 4'b0000;
    assign pprot   = prot_q;

endmodule

`default_nettype wire

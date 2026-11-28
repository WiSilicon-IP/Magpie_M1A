// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// soc_mem_fpga.v -- FPGA block-RAM implementation of soc_mem_t28.
//
// FPGA builds only. The FPGA filelist (fpga/scripts/filelist.tcl) drops
// ip/sys/soc_mem/rtl/soc_mem_t28.v and compiles this file instead, so the
// SoC top (MEM_READ_LATENCY=1, hierarchy g_tmem.u_rom / g_tmem.u_sram) is
// used unchanged. Same register-bus contract as soc_mem_t28:
//   en=1, wstrb==0 : read, rdata valid one cycle later (held until next read)
//   en=1, wstrb!=0 : byte-masked write on this edge; READ_ONLY -> err=1
//
// Why not soc_mem (MEM_READ_LATENCY=0)? Its read is combinational, which an
// FPGA can only build from LUT RAM: 128 KB of LUT RAM does not fit a Zynq-7020.
// Block RAM needs a registered read, i.e. the latency-1 path that the SoC
// already verifies with the 28 nm macro models (sw/sim SOC_MEM=t28).
//
// Memory is four byte lanes (lane l = bits 8l+7:8l). A 4096-word ROM lane is
// exactly one RAMB36 in 4K x 9 mode, which gives fpga/scripts/gen_mmi.tcl a
// fixed layout for updatemem (swap firmware without re-implementing).
// INIT_HEX "<path>" loads "<path>.b0" .. "<path>.b3": one byte per line, made
// by fpga/scripts/hex2lanes.py from the sw/ 32-bit word hex.
// ---------------------------------------------------------------------------
`default_nettype none
module soc_mem_t28 #(
    parameter integer WORDS      = 32768,
    parameter integer BANK_WORDS = 8192,    // unused on FPGA (kept for the SoC top)
    parameter         READ_ONLY  = 0,
    parameter         INIT_HEX   = "",
    parameter [1:0]   ROM_TSEL   = 2'b01    // unused on FPGA
) (
    input  wire        clk,
    input  wire        en,
    input  wire [31:0] addr,
    input  wire [3:0]  wstrb,
    input  wire [31:0] wdata,
    output wire [31:0] rdata,
    output wire        err
);
    localparam integer IW = $clog2(WORDS);

    wire [IW-1:0] idx      = addr[IW+1:2];
    wire          is_write = en & (wstrb != 4'b0000);
    wire          is_read  = en & (wstrb == 4'b0000);

    assign err = is_write & (READ_ONLY != 0);

    genvar l;
    generate for (l = 0; l < 4; l = l + 1) begin : g_lane
        (* ram_style = "block" *) reg [7:0] mem [0:WORDS-1];
        reg [7:0] q;

        localparam [7:0] LANE_CH = 8'h30 + l;   // ASCII '0' + l
        if (INIT_HEX != "") begin : g_init
            initial $readmemh({INIT_HEX, ".b", LANE_CH}, mem);
        end else begin : g_zero
            // Block RAM without INIT is all-zero after configuration; model that so
            // simulation matches the board (e.g. the SRAM mailbox marker at 0x2001FFF4).
            integer k;
            initial for (k = 0; k < WORDS; k = k + 1) mem[k] = 8'h00;
        end

        always @(posedge clk) begin
            if (is_read)
                q <= mem[idx];
            else if (is_write && wstrb[l] && (READ_ONLY == 0))
                mem[idx] <= wdata[8*l +: 8];
        end
        assign rdata[8*l +: 8] = q;
    end endgenerate
endmodule
`default_nettype wire

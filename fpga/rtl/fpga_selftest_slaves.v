// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// fpga_selftest_slaves.v -- synthesizable stand-ins for the SoC testbench BFMs
// (soc/dv/tb_magpie_soc.sv), so the sw/examples run unchanged on a bare board.
// Both run on the SoC clock and see the SoC's own pad signals (synchronous,
// no CDC), sampled with one register stage for edge detection.
//
//   fpga_spi_slave   ~ spi_slave_bfm with txq = {8'h3c}: SPI mode 0, MSB first,
//                      8-bit frames, returns 8'h3c in every frame on its CS.
//   fpga_i2c_eeprom  ~ i2c_slave_bfm: 7-bit address 0x50, 256-byte memory
//                      preset to mem[i] = i ^ 8'hA5, first written byte sets
//                      the pointer, pointer auto-increments, no clock stretch.
// ---------------------------------------------------------------------------
`default_nettype none
module fpga_spi_slave #(
    parameter [7:0] TX_BYTE = 8'h3c
) (
    input  wire clk,
    input  wire rst_n,
    input  wire sck,
    input  wire cs_n,
    output reg  miso
);
    reg       sck_q, cs_q;
    reg [2:0] bi;                                    // index of the bit on MISO, MSB = 0
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sck_q <= 1'b0; cs_q <= 1'b1; bi <= 3'd0; miso <= 1'b1;
        end else begin
            sck_q <= sck;
            cs_q  <= cs_n;
            if (cs_q && !cs_n) begin                 // CS asserted: first bit out
                miso <= TX_BYTE[7];
                bi   <= 3'd1;
            end else if (!cs_n && sck_q && !sck) begin   // mode 0: drive on falling
                miso <= TX_BYTE[3'd7 - bi];
                bi   <= bi + 3'd1;                   // wraps: 8th edge starts next frame
            end
        end
    end
endmodule

module fpga_i2c_eeprom #(
    parameter [6:0] ADDR = 7'h50
) (
    input  wire clk,
    input  wire rst_n,
    input  wire scl,          // resolved bus lines (wired-AND of all drivers)
    input  wire sda,
    output reg  sda_low       // 1 = pull SDA low
);
    localparam [2:0] S_IDLE = 3'd0, S_ADDR = 3'd1, S_ACKA = 3'd2, S_WR = 3'd3,
                     S_ACKW = 3'd4, S_RD = 3'd5, S_MACK = 3'd6;

    reg [7:0] mem [0:255];
    integer i;
    initial for (i = 0; i < 256; i = i + 1) mem[i] = i[7:0] ^ 8'hA5;

    reg       scl_q, sda_q;
    reg [2:0] st;
    reg [3:0] bitcnt;
    reg [7:0] sh, ptr, dout;
    reg       rw, first, mack;

    wire scl_rise = !scl_q && scl;
    wire scl_fall = scl_q && !scl;
    wire start    = scl_q && scl && sda_q && !sda;
    wire stop     = scl_q && scl && !sda_q && sda;

    always @(posedge clk) begin
        if (st == S_WR && scl_fall && bitcnt == 4'd8 && !first)
            mem[ptr] <= sh;
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            scl_q <= 1'b1; sda_q <= 1'b1; st <= S_IDLE; bitcnt <= 4'd0;
            sh <= 8'h00; ptr <= 8'h00; dout <= 8'h00; rw <= 1'b0; first <= 1'b0;
            mack <= 1'b0; sda_low <= 1'b0;
        end else begin
            scl_q <= scl;
            sda_q <= sda;
            if (start) begin
                st <= S_ADDR; bitcnt <= 4'd0; sda_low <= 1'b0;
            end else if (stop) begin
                st <= S_IDLE; sda_low <= 1'b0;
            end else if (scl_rise) begin
                case (st)
                    S_ADDR, S_WR: begin sh <= {sh[6:0], sda}; bitcnt <= bitcnt + 4'd1; end
                    S_MACK:       mack <= !sda;
                    default: ;
                endcase
            end else if (scl_fall) begin
                case (st)
                    S_ADDR: if (bitcnt == 4'd8) begin
                        if (sh[7:1] == ADDR) begin
                            sda_low <= 1'b1; rw <= sh[0]; st <= S_ACKA;
                        end else
                            st <= S_IDLE;
                    end
                    S_ACKA: begin
                        bitcnt <= 4'd0;
                        if (rw) begin
                            dout <= mem[ptr]; sda_low <= !mem[ptr][7]; ptr <= ptr + 8'd1; st <= S_RD;
                        end else begin
                            sda_low <= 1'b0; first <= 1'b1; st <= S_WR;
                        end
                    end
                    S_WR: if (bitcnt == 4'd8) begin
                        if (first) ptr <= sh; else ptr <= ptr + 8'd1;   // mem write above
                        first <= 1'b0; sda_low <= 1'b1; st <= S_ACKW;
                    end
                    S_ACKW: begin sda_low <= 1'b0; bitcnt <= 4'd0; st <= S_WR; end
                    S_RD: begin
                        bitcnt <= bitcnt + 4'd1;
                        if (bitcnt == 4'd7) begin sda_low <= 1'b0; st <= S_MACK; end
                        else                sda_low <= !dout[3'd6 - bitcnt[2:0]];
                    end
                    S_MACK: if (mack) begin
                        dout <= mem[ptr]; sda_low <= !mem[ptr][7]; ptr <= ptr + 8'd1;
                        bitcnt <= 4'd0; st <= S_RD;
                    end else
                        st <= S_IDLE;
                    default: ;
                endcase
            end
        end
    end
endmodule
`default_nettype wire

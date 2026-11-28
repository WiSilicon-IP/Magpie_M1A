// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// magpie_pynq_ctrl.v -- AXI4-Lite control/console block for running the Magpie
// SoC under PYNQ Linux (Zynq PS on M_AXI_GP0, same clock as the SoC).
//
// Registers (byte offsets, 32-bit):
//   0x00 ID        RO  0x4D47_5059 ("MGPY")
//   0x04 CTRL      RW  [0] run: 1 = SoC out of reset (reset value 0 = held)
//                      [1] selftest: 1 = force self-test wiring (reset value 1)
//                      [2] rx_clear: write 1 to empty the console FIFO (self-clearing)
//   0x08 STATUS    RO  [0] fw_pass [1] fw_fail [2] trap [5:3] rst_cause
//                      [8] console FIFO overflowed since rx_clear [9] tx busy
//   0x0C RXDATA    RO  read pops one console byte: [8] valid, [7:0] byte
//   0x10 RXCOUNT   RO  bytes waiting in the console FIFO
//   0x14 TXDATA    WO  [7:0] byte sent to the SoC UART RX (ignored while busy)
//   0x18 CLK_HZ    RO  SoC / AXI clock frequency (parameter)
//   0x1C CYCLES    RO  clock cycles since run was last set (saturating)
// Console: 8N1 at BAUD on the SoC uart_tx, captured into a FIFO_BYTES deep FIFO.
// ---------------------------------------------------------------------------
`default_nettype none
module magpie_pynq_ctrl #(
    parameter integer CLK_HZ     = 50_000_000,
    parameter integer BAUD       = 115_200,
    parameter integer FIFO_BYTES = 2048
) (
    input  wire        clk,
    input  wire        rst_n,
    // AXI4-Lite slave
    input  wire [11:0] s_axi_awaddr,
    input  wire        s_axi_awvalid,
    output reg         s_axi_awready,
    input  wire [31:0] s_axi_wdata,
    input  wire [3:0]  s_axi_wstrb,
    input  wire        s_axi_wvalid,
    output reg         s_axi_wready,
    output reg  [1:0]  s_axi_bresp,
    output reg         s_axi_bvalid,
    input  wire        s_axi_bready,
    input  wire [11:0] s_axi_araddr,
    input  wire        s_axi_arvalid,
    output reg         s_axi_arready,
    output reg  [31:0] s_axi_rdata,
    output reg  [1:0]  s_axi_rresp,
    output reg         s_axi_rvalid,
    input  wire        s_axi_rready,
    // SoC side
    output wire        soc_run,
    output wire        selftest,
    input  wire        soc_uart_tx,      // SoC transmits -> captured here
    output wire        soc_uart_rx,      // driven by TXDATA
    input  wire        fw_pass,
    input  wire        fw_fail,
    input  wire        trap,
    input  wire [2:0]  rst_cause
);
    localparam integer DIV = (CLK_HZ + BAUD / 2) / BAUD;   // clocks per bit
    localparam integer FW  = $clog2(FIFO_BYTES);

    // ------------------------------------------------------------ registers
    reg        run_q, st_q;
    reg [31:0] cycles;
    assign soc_run  = run_q;
    assign selftest = st_q;

    // ------------------------------------------------------------ console RX (SoC TX)
    reg [2:0]  rx_sync;
    always @(posedge clk) rx_sync <= {rx_sync[1:0], soc_uart_tx};
    wire       rxd = rx_sync[2];
    reg [15:0] rx_cnt;
    reg [3:0]  rx_bit;
    reg [7:0]  rx_sh;
    reg        rx_busy, rx_stb;
    reg [7:0]  rx_byte;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rx_busy <= 1'b0; rx_cnt <= 16'd0; rx_bit <= 4'd0; rx_sh <= 8'd0; rx_stb <= 1'b0; rx_byte <= 8'd0;
        end else begin
            rx_stb <= 1'b0;
            if (!rx_busy) begin
                if (!rxd) begin rx_busy <= 1'b1; rx_cnt <= DIV / 2; rx_bit <= 4'd0; end
            end else if (rx_cnt != 16'd0) begin
                rx_cnt <= rx_cnt - 16'd1;
            end else begin
                rx_cnt <= DIV - 1;
                rx_bit <= rx_bit + 4'd1;
                if (rx_bit == 4'd0) begin
                    if (rxd) rx_busy <= 1'b0;               // false start bit
                end else if (rx_bit <= 4'd8) begin
                    rx_sh <= {rxd, rx_sh[7:1]};
                end else begin                              // stop bit
                    rx_busy <= 1'b0;
                    if (rxd) begin rx_stb <= 1'b1; rx_byte <= rx_sh; end
                end
            end
        end
    end

    // ------------------------------------------------------------ console FIFO
    reg [7:0]  fifo [0:FIFO_BYTES-1];
    reg [FW:0] wp, rp;
    reg        ovf;
    wire [FW:0] count = wp - rp;
    wire       full  = (count == FIFO_BYTES);
    wire       empty = (count == 0);
    reg        pop, clr;
    always @(posedge clk) if (rx_stb && !full) fifo[wp[FW-1:0]] <= rx_byte;
    wire [7:0] fifo_head = fifo[rp[FW-1:0]];

    // ------------------------------------------------------------ console TX (SoC RX)
    reg [15:0] tx_cnt;
    reg [3:0]  tx_bit;
    reg [9:0]  tx_sh;
    reg        tx_busy;
    reg        tx_go;
    reg [7:0]  tx_byte;
    assign soc_uart_rx = tx_busy ? tx_sh[0] : 1'b1;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tx_busy <= 1'b0; tx_cnt <= 16'd0; tx_bit <= 4'd0; tx_sh <= 10'h3FF;
        end else if (!tx_busy) begin
            if (tx_go) begin tx_busy <= 1'b1; tx_sh <= {1'b1, tx_byte, 1'b0}; tx_cnt <= DIV - 1; tx_bit <= 4'd0; end
        end else if (tx_cnt != 16'd0) begin
            tx_cnt <= tx_cnt - 16'd1;
        end else begin
            tx_cnt <= DIV - 1;
            tx_sh  <= {1'b1, tx_sh[9:1]};
            tx_bit <= tx_bit + 4'd1;
            if (tx_bit == 4'd9) tx_busy <= 1'b0;
        end
    end

    // ------------------------------------------------------------ AXI4-Lite
    reg [11:0] awaddr_q;
    reg        aw_have, w_have;
    reg [31:0] wdata_q;
    reg [3:0]  wstrb_q;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            s_axi_awready <= 1'b0; s_axi_wready <= 1'b0; s_axi_bvalid <= 1'b0; s_axi_bresp <= 2'b00;
            s_axi_arready <= 1'b0; s_axi_rvalid <= 1'b0; s_axi_rresp <= 2'b00; s_axi_rdata <= 32'd0;
            aw_have <= 1'b0; w_have <= 1'b0; awaddr_q <= 12'd0; wdata_q <= 32'd0; wstrb_q <= 4'd0;
            run_q <= 1'b0; st_q <= 1'b1; cycles <= 32'd0;
            wp <= 0; rp <= 0; ovf <= 1'b0; tx_go <= 1'b0; tx_byte <= 8'd0;
        end else begin
            tx_go <= 1'b0;
            if (run_q && cycles != 32'hFFFF_FFFF) cycles <= cycles + 32'd1;
            // console FIFO write side
            if (rx_stb) begin
                if (full) ovf <= 1'b1; else wp <= wp + 1'b1;
            end
            // write address / data channels (accept independently)
            s_axi_awready <= !aw_have && s_axi_awvalid && !s_axi_awready;
            s_axi_wready  <= !w_have  && s_axi_wvalid  && !s_axi_wready;
            if (s_axi_awready && s_axi_awvalid) begin aw_have <= 1'b1; awaddr_q <= s_axi_awaddr; end
            if (s_axi_wready && s_axi_wvalid)   begin w_have <= 1'b1; wdata_q <= s_axi_wdata; wstrb_q <= s_axi_wstrb; end
            if (aw_have && w_have && !s_axi_bvalid) begin
                aw_have <= 1'b0; w_have <= 1'b0;
                s_axi_bvalid <= 1'b1; s_axi_bresp <= 2'b00;
                case (awaddr_q[7:2])
                    6'h01: if (wstrb_q[0]) begin
                        if (wdata_q[0] && !run_q) cycles <= 32'd0;
                        run_q <= wdata_q[0];
                        st_q  <= wdata_q[1];
                        if (wdata_q[2]) begin rp <= wp + (rx_stb && !full); ovf <= 1'b0; end
                    end
                    6'h05: if (wstrb_q[0] && !tx_busy) begin tx_byte <= wdata_q[7:0]; tx_go <= 1'b1; end
                    default: ;
                endcase
            end
            if (s_axi_bvalid && s_axi_bready) s_axi_bvalid <= 1'b0;
            // read channel
            s_axi_arready <= !s_axi_arready && !s_axi_rvalid && s_axi_arvalid;
            if (s_axi_arready && s_axi_arvalid) begin
                s_axi_rvalid <= 1'b1; s_axi_rresp <= 2'b00;
                case (s_axi_araddr[7:2])
                    6'h00: s_axi_rdata <= 32'h4D47_5059;
                    6'h01: s_axi_rdata <= {29'd0, 1'b0, st_q, run_q};
                    6'h02: s_axi_rdata <= {22'd0, tx_busy, ovf, 2'b00, rst_cause, trap, fw_fail, fw_pass};
                    6'h03: begin
                        s_axi_rdata <= {23'd0, !empty, empty ? 8'd0 : fifo_head};
                        if (!empty) rp <= rp + 1'b1;
                    end
                    6'h04: s_axi_rdata <= {{(31 - FW){1'b0}}, count};
                    6'h06: s_axi_rdata <= CLK_HZ;
                    6'h07: s_axi_rdata <= cycles;
                    default: s_axi_rdata <= 32'd0;
                endcase
            end
            if (s_axi_rvalid && s_axi_rready) s_axi_rvalid <= 1'b0;
        end
    end
endmodule
`default_nettype wire

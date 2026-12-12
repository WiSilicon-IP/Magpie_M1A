// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// magpie_fpga_core.v -- board-independent FPGA shell around magpie_soc_top.
//
// The SoC is used unchanged with MEM_READ_LATENCY=1; soc_mem_t28 resolves to
// fpga/rtl/soc_mem_fpga.v (block RAM). Board tops add clocking and pads.
//
// selftest=1 (default switch position) reproduces the SoC testbench wiring so
// every sw/example runs on a bare board:
//   gpio_i      = {31'b0, gpio_o[8]}          (TB: bit 8 -> bit 0 wire)
//   SPI CS0     -> fpga_spi_slave (returns 8'h3c, as the TB spi_slave_bfm)
//   I2C         -> fpga_i2c_eeprom @0x50 on the bus (as the TB i2c_slave_bfm)
//   CAN rx      =  can_tx & can_rx_pad        (TB: can_tx -> can_rx)
// selftest=0: gpio_i comes from the board inputs (buttons/switches/PMOD).
// The I2C EEPROM, the CAN tx->rx path and the external pads stay connected in
// both modes (open-drain / dominant-low buses resolve as wired-AND), except that in
// selftest mode the I2C lines do not read the pads back: only the FPGA's weak internal
// pull-up raises the PMOD pins, and the slow rising edge (~1 us) made the board-only
// I2C failures (slave saw SDA rise during SCL high = STOP). Self-test checks the logic;
// the pads are still driven for observation.
//
// Status outputs: gpio_o[28] = firmware PASS, gpio_o[29] = firmware FAIL (set
// by fpga/sw/board_exit.c), trap, and a clock heartbeat.
// ---------------------------------------------------------------------------
`default_nettype none
module magpie_fpga_core #(
    parameter ROM_HEX = ""          // "<path>" -> <path>.b0..b3 (see soc_mem_fpga.v)
) (
    input  wire        clk,
    input  wire        rst_n,       // asynchronous, active low (synchronised in soc_rstgen)
    input  wire        selftest,    // quasi-static board switch
    // UART
    output wire        uart_tx,
    input  wire        uart_rx,
    // GPIO
    input  wire [31:0] gpio_in,     // board inputs, used when selftest=0
    output wire [31:0] gpio_o,
    output wire [31:0] gpio_oe,
    // SPI master pads (tri-state: drive when *_oe)
    output wire        spi_sck_o,
    output wire        spi_sck_oe,
    output wire        spi_mosi_o,
    output wire        spi_mosi_oe,
    output wire [3:0]  spi_cs_n_o,
    output wire        spi_cs_n_oe,
    input  wire        spi_miso_pad,
    // I2C open-drain pads: *_pull = 1 drives the pad low, *_pad = pad level
    output wire        i2c_scl_pull,
    output wire        i2c_sda_pull,
    input  wire        i2c_scl_pad,
    input  wire        i2c_sda_pad,
    // CAN (to an external transceiver, if any)
    output wire        can_tx,
    input  wire        can_rx_pad,
    // status
    output wire        trap,
    output wire        fw_pass,
    output wire        fw_fail,
    output wire        heartbeat,
    output wire [2:0]  rst_cause
);
    // ---------------------------------------------------------------- quasi-static switch
    reg [1:0] st_sync;
    always @(posedge clk) st_sync <= {st_sync[0], selftest};
    wire st = st_sync[1];

    // ---------------------------------------------------------------- SPI
    wire sck_o, sck_oe, mosi_o, mosi_oe, miso_o_unused, miso_oe_unused, cs_oe;
    wire [3:0] cs_n;
    wire st_miso;
    fpga_spi_slave u_spi_slave (
        .clk(clk), .rst_n(rst_n), .sck(sck_o), .cs_n(cs_n[0] | ~cs_oe), .miso(st_miso));
    // CS0 belongs to the self-test slave in selftest mode, otherwise the pad.
    wire spi_miso_i = (st && !cs_n[0] && cs_oe) ? st_miso : spi_miso_pad;
    assign spi_sck_o   = sck_o;   assign spi_sck_oe  = sck_oe;
    assign spi_mosi_o  = mosi_o;  assign spi_mosi_oe = mosi_oe;
    assign spi_cs_n_o  = cs_n;    assign spi_cs_n_oe = cs_oe;

    // ---------------------------------------------------------------- I2C (wired-AND)
    wire scl_o_unused, sda_o_unused, scl_oe, sda_oe, ee_sda_low;
    wire scl_line = ~scl_oe & (st | i2c_scl_pad);
    wire sda_line = ~sda_oe & ~ee_sda_low & (st | i2c_sda_pad);
    fpga_i2c_eeprom u_eeprom (
        .clk(clk), .rst_n(rst_n), .scl(scl_line), .sda(sda_line), .sda_low(ee_sda_low));
    assign i2c_scl_pull = scl_oe;
    assign i2c_sda_pull = sda_oe | ee_sda_low;

    // ---------------------------------------------------------------- GPIO / CAN
    wire [31:0] soc_gpio_o, soc_gpio_oe;
    wire [31:0] soc_gpio_i = st ? {31'b0, soc_gpio_o[8]} : gpio_in;
    assign gpio_o  = soc_gpio_o;
    assign gpio_oe = soc_gpio_oe;
    wire can_tx_w;
    assign can_tx = can_tx_w;

    // ---------------------------------------------------------------- SoC
    wire [31:0] dbg_pc, dbg_instr;
    wire        tdo_unused;
    magpie_soc_top #(
        .ROM_HEX(ROM_HEX),
        .MEM_READ_LATENCY(1)
    ) u_soc (
        .clk(clk), .por_n(rst_n),
        .tck(1'b0), .tms(1'b1), .tdi(1'b0), .tdo(tdo_unused),
        .uart_tx_o(uart_tx), .uart_rx_i(uart_rx),
        .gpio_i(soc_gpio_i), .gpio_o(soc_gpio_o), .gpio_oe(soc_gpio_oe),
        .spi_sck_o(sck_o), .spi_sck_oe(sck_oe), .spi_sck_i(sck_o),
        .spi_mosi_o(mosi_o), .spi_mosi_oe(mosi_oe), .spi_mosi_i(mosi_o),
        .spi_miso_o(miso_o_unused), .spi_miso_oe(miso_oe_unused), .spi_miso_i(spi_miso_i),
        .spi_cs_n_o(cs_n), .spi_cs_n_oe(cs_oe), .spi_cs_n_i(cs_n[0]),
        .i2c_scl_o(scl_o_unused), .i2c_scl_oe(scl_oe), .i2c_scl_i(scl_line),
        .i2c_sda_o(sda_o_unused), .i2c_sda_oe(sda_oe), .i2c_sda_i(sda_line),
        .can_tx_o(can_tx_w), .can_rx_i(can_tx_w & can_rx_pad),
        .trap(trap), .rst_cause(rst_cause), .dbg_pc(dbg_pc), .dbg_instr(dbg_instr)
    );

    assign fw_pass = soc_gpio_oe[28] & soc_gpio_o[28];
    assign fw_fail = soc_gpio_oe[29] & soc_gpio_o[29];

    reg [25:0] hb;
    always @(posedge clk) hb <= hb + 26'd1;
    assign heartbeat = hb[25];
endmodule
`default_nettype wire

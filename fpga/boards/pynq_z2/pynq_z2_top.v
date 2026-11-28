// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// pynq_z2_top.v -- Magpie M1A SoC on the TUL PYNQ-Z2 (xc7z020clg400-1), PL only.
//
// Clock : 125 MHz sysclk (H16) -> MMCM -> SoC clock (CLK_DIV, default 20 -> 50 MHz)
// Reset : BTN0 (held) or MMCM unlocked
// Switch: SW0 = 0 self-test wiring (run sw/examples as in simulation), 1 = board I/O
// LEDs  : LD0..LD3 = GPIO[3:0]
//         LD4 green = firmware PASS, LD4 red = firmware FAIL, LD4 blue = trap
//         LD5 blue = heartbeat (clock running), LD5 red = reset held
// PMOD JA: 1 UART TX (FPGA out)  2 UART RX (FPGA in)  3 CAN TX  4 CAN RX
//          7 I2C SCL  8 I2C SDA  (open drain, internal pull-ups)
// PMOD JB: 1 SPI CS0_n  2 SPI MOSI  3 SPI MISO  4 SPI SCK  7 SPI CS1_n
// The on-board USB-UART belongs to the PS (MIO), so the console needs a 3.3 V
// USB-UART adapter on JA1/JA2 (+GND on JA pin 5 or 11).
// GPIO inputs in board mode (SW0=1): gpio_in[0] = BTN1, [1] = BTN2, [2] = BTN3, [3] = SW1.
// ---------------------------------------------------------------------------
`default_nettype none
module pynq_z2_top #(
    parameter         ROM_HEX = "",
    parameter real    CLK_DIV = 20.0     // 1000 MHz VCO / CLK_DIV = SoC clock
) (
    input  wire       sysclk,
    input  wire [3:0] btn,
    input  wire [1:0] sw,
    output wire [3:0] led,
    output wire       led4_r, led4_g, led4_b,
    output wire       led5_r, led5_g, led5_b,
    // PMOD JA
    output wire       ja_uart_tx,
    input  wire       ja_uart_rx,
    output wire       ja_can_tx,
    input  wire       ja_can_rx,
    inout  wire       ja_i2c_scl,
    inout  wire       ja_i2c_sda,
    // PMOD JB
    output wire       jb_spi_cs0_n,
    output wire       jb_spi_mosi,
    input  wire       jb_spi_miso,
    output wire       jb_spi_sck,
    output wire       jb_spi_cs1_n
);
    // ---------------------------------------------------------------- clock
    wire clkin_buf, clkfb, clkfb_buf, clk_mmcm, clk, locked;
    IBUF u_ibuf (.I(sysclk), .O(clkin_buf));
    MMCME2_BASE #(
        .CLKIN1_PERIOD   (8.000),
        .DIVCLK_DIVIDE   (1),
        .CLKFBOUT_MULT_F (8.000),           // VCO 1000 MHz
        .CLKOUT0_DIVIDE_F(CLK_DIV)
    ) u_mmcm (
        .CLKIN1(clkin_buf), .CLKFBIN(clkfb_buf), .CLKFBOUT(clkfb), .CLKFBOUTB(),
        .CLKOUT0(clk_mmcm), .CLKOUT0B(), .CLKOUT1(), .CLKOUT1B(), .CLKOUT2(), .CLKOUT2B(),
        .CLKOUT3(), .CLKOUT3B(), .CLKOUT4(), .CLKOUT5(), .CLKOUT6(),
        .LOCKED(locked), .PWRDWN(1'b0), .RST(1'b0));
    BUFG u_bufg_fb  (.I(clkfb),    .O(clkfb_buf));
    BUFG u_bufg_clk (.I(clk_mmcm), .O(clk));

    wire rst_n = locked & ~btn[0];          // async; synchronised inside soc_rstgen

    // ---------------------------------------------------------------- I2C pads
    wire scl_pull, sda_pull, scl_in, sda_in;
    IOBUF u_scl (.IO(ja_i2c_scl), .I(1'b0), .T(~scl_pull), .O(scl_in));
    IOBUF u_sda (.IO(ja_i2c_sda), .I(1'b0), .T(~sda_pull), .O(sda_in));

    // ---------------------------------------------------------------- SPI pads
    wire sck_o, sck_oe, mosi_o, mosi_oe, cs_oe;
    wire [3:0] cs_n;
    OBUFT u_sck  (.O(jb_spi_sck),   .I(sck_o),   .T(~sck_oe));
    OBUFT u_mosi (.O(jb_spi_mosi),  .I(mosi_o),  .T(~mosi_oe));
    OBUFT u_cs0  (.O(jb_spi_cs0_n), .I(cs_n[0]), .T(~cs_oe));
    OBUFT u_cs1  (.O(jb_spi_cs1_n), .I(cs_n[1]), .T(~cs_oe));

    // ---------------------------------------------------------------- core
    wire [31:0] gpio_o, gpio_oe;
    wire trap, fw_pass, fw_fail, heartbeat;
    wire [2:0] rst_cause;
    magpie_fpga_core #(.ROM_HEX(ROM_HEX)) u_core (
        .clk(clk), .rst_n(rst_n), .selftest(~sw[0]),
        .uart_tx(ja_uart_tx), .uart_rx(ja_uart_rx),
        .gpio_in({28'b0, sw[1], btn[3:1]}), .gpio_o(gpio_o), .gpio_oe(gpio_oe),
        .spi_sck_o(sck_o), .spi_sck_oe(sck_oe), .spi_mosi_o(mosi_o), .spi_mosi_oe(mosi_oe),
        .spi_cs_n_o(cs_n), .spi_cs_n_oe(cs_oe), .spi_miso_pad(jb_spi_miso),
        .i2c_scl_pull(scl_pull), .i2c_sda_pull(sda_pull), .i2c_scl_pad(scl_in), .i2c_sda_pad(sda_in),
        .can_tx(ja_can_tx), .can_rx_pad(ja_can_rx),
        .trap(trap), .fw_pass(fw_pass), .fw_fail(fw_fail), .heartbeat(heartbeat),
        .rst_cause(rst_cause));

    assign led    = gpio_o[3:0] & gpio_oe[3:0];
    assign led4_g = fw_pass;
    assign led4_r = fw_fail;
    assign led4_b = trap;
    assign led5_b = heartbeat;
    assign led5_r = ~rst_n;
    assign led5_g = 1'b0;
endmodule
`default_nettype wire

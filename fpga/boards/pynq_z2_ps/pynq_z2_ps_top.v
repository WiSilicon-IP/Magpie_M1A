// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// ---------------------------------------------------------------------------
// pynq_z2_ps_top.v -- Magpie M1A SoC as a PYNQ overlay on the PYNQ-Z2.
//
// The board boots PYNQ Linux from SD (JP4 = SD). Loading this bitstream with
// pynq.Overlay keeps the PS running; Linux talks to magpie_pynq_ctrl at
// 0x4000_0000 (M_AXI_GP0) to hold/release the SoC and read its UART console.
// Clock : FCLK_CLK0 40 MHz from the PS (SoC and AXI share it)
// Reset : PS peripheral reset, CTRL.run (Linux), BTN0
// LEDs  : as pynq_z2_top (LD0-3 GPIO[3:0], LD4 G/R/B = PASS/FAIL/trap,
//         LD5 B = heartbeat, LD5 R = SoC held in reset)
// The SoC UART is also driven to PMOD JA1/JA2 for an optional external adapter
// (JA2 is ignored while Linux is sending through TXDATA).
// ---------------------------------------------------------------------------
`default_nettype none
module pynq_z2_ps_top #(
    parameter ROM_HEX = "",
    parameter integer CLK_HZ = 40_000_000   // FCLK_CLK0 (board.tcl vco_mhz)
) (
    // PS (board preset; no user constraints needed)
    inout  wire [14:0] DDR_addr,
    inout  wire [2:0]  DDR_ba,
    inout  wire        DDR_cas_n,
    inout  wire        DDR_ck_n,
    inout  wire        DDR_ck_p,
    inout  wire        DDR_cke,
    inout  wire        DDR_cs_n,
    inout  wire [3:0]  DDR_dm,
    inout  wire [31:0] DDR_dq,
    inout  wire [3:0]  DDR_dqs_n,
    inout  wire [3:0]  DDR_dqs_p,
    inout  wire        DDR_odt,
    inout  wire        DDR_ras_n,
    inout  wire        DDR_reset_n,
    inout  wire        DDR_we_n,
    inout  wire        FIXED_IO_ddr_vrn,
    inout  wire        FIXED_IO_ddr_vrp,
    inout  wire [53:0] FIXED_IO_mio,
    inout  wire        FIXED_IO_ps_clk,
    inout  wire        FIXED_IO_ps_porb,
    inout  wire        FIXED_IO_ps_srstb,
    // board
    input  wire [3:0]  btn,
    input  wire [1:0]  sw,
    output wire [3:0]  led,
    output wire        led4_r, led4_g, led4_b,
    output wire        led5_r, led5_g, led5_b,
    output wire        ja_uart_tx,
    input  wire        ja_uart_rx,
    output wire        ja_can_tx,
    input  wire        ja_can_rx,
    inout  wire        ja_i2c_scl,
    inout  wire        ja_i2c_sda,
    output wire        jb_spi_cs0_n,
    output wire        jb_spi_mosi,
    input  wire        jb_spi_miso,
    output wire        jb_spi_sck,
    output wire        jb_spi_cs1_n
);
    // ---------------------------------------------------------------- PS
    wire        clk, aresetn;
    wire [31:0] awaddr, araddr, wdata, rdata;
    wire [3:0]  wstrb;
    wire [2:0]  awprot, arprot;
    wire [1:0]  bresp, rresp;
    wire        awvalid, awready, wvalid, wready, bvalid, bready;
    wire        arvalid, arready, rvalid, rready;
    magpie_ps_wrapper u_ps (
        .DDR_addr(DDR_addr), .DDR_ba(DDR_ba), .DDR_cas_n(DDR_cas_n), .DDR_ck_n(DDR_ck_n),
        .DDR_ck_p(DDR_ck_p), .DDR_cke(DDR_cke), .DDR_cs_n(DDR_cs_n), .DDR_dm(DDR_dm),
        .DDR_dq(DDR_dq), .DDR_dqs_n(DDR_dqs_n), .DDR_dqs_p(DDR_dqs_p), .DDR_odt(DDR_odt),
        .DDR_ras_n(DDR_ras_n), .DDR_reset_n(DDR_reset_n), .DDR_we_n(DDR_we_n),
        .FIXED_IO_ddr_vrn(FIXED_IO_ddr_vrn), .FIXED_IO_ddr_vrp(FIXED_IO_ddr_vrp),
        .FIXED_IO_mio(FIXED_IO_mio), .FIXED_IO_ps_clk(FIXED_IO_ps_clk),
        .FIXED_IO_ps_porb(FIXED_IO_ps_porb), .FIXED_IO_ps_srstb(FIXED_IO_ps_srstb),
        .FCLK(clk), .ARESETN(aresetn),
        .M_AXI_awaddr(awaddr), .M_AXI_awprot(awprot), .M_AXI_awvalid(awvalid), .M_AXI_awready(awready),
        .M_AXI_wdata(wdata), .M_AXI_wstrb(wstrb), .M_AXI_wvalid(wvalid), .M_AXI_wready(wready),
        .M_AXI_bresp(bresp), .M_AXI_bvalid(bvalid), .M_AXI_bready(bready),
        .M_AXI_araddr(araddr), .M_AXI_arprot(arprot), .M_AXI_arvalid(arvalid), .M_AXI_arready(arready),
        .M_AXI_rdata(rdata), .M_AXI_rresp(rresp), .M_AXI_rvalid(rvalid), .M_AXI_rready(rready));

    // ---------------------------------------------------------------- control / console
    wire run, st_force, cons_rx, soc_tx;
    wire trap, fw_pass, fw_fail, heartbeat;
    wire [2:0] rst_cause;
    magpie_pynq_ctrl #(.CLK_HZ(CLK_HZ)) u_ctrl (
        .clk(clk), .rst_n(aresetn),
        .s_axi_awaddr(awaddr[11:0]), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr[11:0]), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .soc_run(run), .selftest(st_force), .soc_uart_tx(soc_tx), .soc_uart_rx(cons_rx),
        .fw_pass(fw_pass), .fw_fail(fw_fail), .trap(trap), .rst_cause(rst_cause));

    wire soc_rst_n = aresetn & run & ~btn[0];   // async; synchronised in soc_rstgen

    // ---------------------------------------------------------------- pads
    wire scl_pull, sda_pull, scl_in, sda_in;
    IOBUF u_scl (.IO(ja_i2c_scl), .I(1'b0), .T(~scl_pull), .O(scl_in));
    IOBUF u_sda (.IO(ja_i2c_sda), .I(1'b0), .T(~sda_pull), .O(sda_in));
    wire sck_o, sck_oe, mosi_o, mosi_oe, cs_oe;
    wire [3:0] cs_n;
    OBUFT u_sck  (.O(jb_spi_sck),   .I(sck_o),   .T(~sck_oe));
    OBUFT u_mosi (.O(jb_spi_mosi),  .I(mosi_o),  .T(~mosi_oe));
    OBUFT u_cs0  (.O(jb_spi_cs0_n), .I(cs_n[0]), .T(~cs_oe));
    OBUFT u_cs1  (.O(jb_spi_cs1_n), .I(cs_n[1]), .T(~cs_oe));

    // ---------------------------------------------------------------- SoC
    wire [31:0] gpio_o, gpio_oe;
    magpie_fpga_core #(.ROM_HEX(ROM_HEX)) u_core (
        .clk(clk), .rst_n(soc_rst_n), .selftest(st_force | ~sw[0]),
        .uart_tx(soc_tx), .uart_rx(cons_rx & ja_uart_rx),
        .gpio_in({28'b0, sw[1], btn[3:1]}), .gpio_o(gpio_o), .gpio_oe(gpio_oe),
        .spi_sck_o(sck_o), .spi_sck_oe(sck_oe), .spi_mosi_o(mosi_o), .spi_mosi_oe(mosi_oe),
        .spi_cs_n_o(cs_n), .spi_cs_n_oe(cs_oe), .spi_miso_pad(jb_spi_miso),
        .i2c_scl_pull(scl_pull), .i2c_sda_pull(sda_pull), .i2c_scl_pad(scl_in), .i2c_sda_pad(sda_in),
        .can_tx(ja_can_tx), .can_rx_pad(ja_can_rx),
        .trap(trap), .fw_pass(fw_pass), .fw_fail(fw_fail), .heartbeat(heartbeat),
        .rst_cause(rst_cause));
    assign ja_uart_tx = soc_tx;

    assign led    = gpio_o[3:0] & gpio_oe[3:0];
    assign led4_g = fw_pass;
    assign led4_r = fw_fail;
    assign led4_b = trap;
    assign led5_b = heartbeat;
    assign led5_r = ~soc_rst_n;
    assign led5_g = run;
endmodule
`default_nettype wire

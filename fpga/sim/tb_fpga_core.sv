// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ps
module tb_fpga_core;
  reg clk = 0, rst_n = 0;
  always #10 clk = ~clk;
  wire uart_tx, fw_pass, fw_fail;
  wire [2:0] rst_cause;
  magpie_fpga_core #(.ROM_HEX("rom")) dut (
    .clk(clk), .rst_n(rst_n), .selftest(1'b1),
    .uart_tx(uart_tx), .uart_rx(1'b1), .gpio_in(32'b0),
    .gpio_o(), .gpio_oe(), .spi_sck_o(), .spi_sck_oe(),
    .spi_mosi_o(), .spi_mosi_oe(), .spi_cs_n_o(), .spi_cs_n_oe(),
    .spi_miso_pad(1'b1), .i2c_scl_pull(), .i2c_sda_pull(),
    .i2c_scl_pad(1'b1), .i2c_sda_pad(1'b1), .can_tx(),
    .can_rx_pad(1'b1), .trap(), .fw_pass(fw_pass), .fw_fail(fw_fail),
    .heartbeat(), .rst_cause(rst_cause)
  );

  // The UART samples at nominal 115200 baud; its integer divider at 50 MHz
  // produces 432 clocks/bit (115741 baud), within the 8N1 tolerance.
  localparam integer BIT_CLKS = 434;
  localparam integer TIMEOUT_CYCLES = 5000000;
  integer cycles = 0, i;
  reg [7:0] ch;
  bit uart_pass = 0, uart_bad = 0, wdt_seen = 0;
  string name, line = "", expected;
  initial begin
    if (!$value$plusargs("test=%s", name)) name = "unknown";
    expected = {"[", name, "] PASS"};
    // Diagnostic only: emulate the reference SoC TB mailbox initialization.
    if ($test$plusargs("init_marker")) begin
      dut.u_soc.g_tmem.u_sram.g_lane[0].mem[32765] = 0;
      dut.u_soc.g_tmem.u_sram.g_lane[1].mem[32765] = 0;
      dut.u_soc.g_tmem.u_sram.g_lane[2].mem[32765] = 0;
      dut.u_soc.g_tmem.u_sram.g_lane[3].mem[32765] = 0;
    end
    repeat (50) @(negedge clk);
    rst_n = 1;
  end
  initial forever begin
    @(negedge uart_tx);
    repeat (BIT_CLKS/2) @(posedge clk);
    if (uart_tx === 1'b0) begin
      for (i=0; i<8; i=i+1) begin
        repeat (BIT_CLKS) @(posedge clk);
        ch[i] = uart_tx;
      end
      repeat (BIT_CLKS) @(posedge clk);
      if (uart_tx !== 1'b1 || $isunknown(ch)) begin
        uart_bad = 1;
        $display("UART_FRAMING_ERROR");
      end else if (ch == 8'h0a) begin
        $display("UART %s", line);
        if (line == expected) uart_pass = 1;
        line = "";
      end else if (ch != 8'h0d) line = {line, string'(ch)};
    end
  end
  always @(posedge clk) if (rst_n && $test$plusargs("diagnose")) begin
    if (dut.u_soc.g_tmem.u_sram.en && |dut.u_soc.g_tmem.u_sram.wstrb && dut.u_soc.g_tmem.u_sram.idx == 32765)
      $display("MARKER_WRITE cycles=%0d data=%h", cycles, dut.u_soc.g_tmem.u_sram.wdata);
    if (dut.u_soc.wdt_rst) $display("WDT_REQUEST cycles=%0d cause=%h", cycles, rst_cause);
  end
  always @(posedge clk) if (rst_n) begin
    cycles <= cycles + 1;
    if (rst_cause[1] === 1'b1) wdt_seen <= 1;
    if (fw_fail === 1'b1) begin
      $display("RESULT FAIL %s cycles=%0d reason=fw_fail", name, cycles); $finish;
    end else if (fw_pass === 1'b1) begin
      if (!uart_pass || uart_bad || (name == "wdt_reset" && !wdt_seen))
        $display("RESULT FAIL %s cycles=%0d reason=uart_or_reset uart_pass=%0d uart_bad=%0d wdt_seen=%0d", name, cycles, uart_pass, uart_bad, wdt_seen);
      else $display("RESULT PASS %s cycles=%0d", name, cycles);
      $finish;
    end else if (cycles >= TIMEOUT_CYCLES) begin
      $display("RESULT FAIL %s cycles=%0d reason=timeout pc=%h cause=%h", name, cycles, dut.dbg_pc, rst_cause); $finish;
    end
  end
endmodule

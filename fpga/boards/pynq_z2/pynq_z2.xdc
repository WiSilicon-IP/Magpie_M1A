# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# PYNQ-Z2 (xc7z020clg400-1) pins for pynq_z2_top. Pin locations from the TUL
# PYNQ-Z2 board files (tul.com.tw:pynq-z2:part0:1.0, part0_pins.xml).

set_property -dict {PACKAGE_PIN H16 IOSTANDARD LVCMOS33} [get_ports sysclk]
create_clock -name sysclk -period 8.000 [get_ports sysclk]

set_property -dict {PACKAGE_PIN D19 IOSTANDARD LVCMOS33} [get_ports {btn[0]}]
set_property -dict {PACKAGE_PIN D20 IOSTANDARD LVCMOS33} [get_ports {btn[1]}]
set_property -dict {PACKAGE_PIN L20 IOSTANDARD LVCMOS33} [get_ports {btn[2]}]
set_property -dict {PACKAGE_PIN L19 IOSTANDARD LVCMOS33} [get_ports {btn[3]}]
set_property -dict {PACKAGE_PIN M20 IOSTANDARD LVCMOS33} [get_ports {sw[0]}]
set_property -dict {PACKAGE_PIN M19 IOSTANDARD LVCMOS33} [get_ports {sw[1]}]

set_property -dict {PACKAGE_PIN R14 IOSTANDARD LVCMOS33} [get_ports {led[0]}]
set_property -dict {PACKAGE_PIN P14 IOSTANDARD LVCMOS33} [get_ports {led[1]}]
set_property -dict {PACKAGE_PIN N16 IOSTANDARD LVCMOS33} [get_ports {led[2]}]
set_property -dict {PACKAGE_PIN M14 IOSTANDARD LVCMOS33} [get_ports {led[3]}]
# RGB LEDs: rgb_led_tri_o_0..5 = LD4 B,G,R, LD5 B,G,R
set_property -dict {PACKAGE_PIN L15 IOSTANDARD LVCMOS33} [get_ports led4_b]
set_property -dict {PACKAGE_PIN G17 IOSTANDARD LVCMOS33} [get_ports led4_g]
set_property -dict {PACKAGE_PIN N15 IOSTANDARD LVCMOS33} [get_ports led4_r]
set_property -dict {PACKAGE_PIN G14 IOSTANDARD LVCMOS33} [get_ports led5_b]
set_property -dict {PACKAGE_PIN L14 IOSTANDARD LVCMOS33} [get_ports led5_g]
set_property -dict {PACKAGE_PIN M15 IOSTANDARD LVCMOS33} [get_ports led5_r]

# PMOD JA
set_property -dict {PACKAGE_PIN Y18 IOSTANDARD LVCMOS33} [get_ports ja_uart_tx]
set_property -dict {PACKAGE_PIN Y19 IOSTANDARD LVCMOS33 PULLUP true} [get_ports ja_uart_rx]
set_property -dict {PACKAGE_PIN Y16 IOSTANDARD LVCMOS33} [get_ports ja_can_tx]
set_property -dict {PACKAGE_PIN Y17 IOSTANDARD LVCMOS33 PULLUP true} [get_ports ja_can_rx]
set_property -dict {PACKAGE_PIN U18 IOSTANDARD LVCMOS33 PULLUP true} [get_ports ja_i2c_scl]
set_property -dict {PACKAGE_PIN U19 IOSTANDARD LVCMOS33 PULLUP true} [get_ports ja_i2c_sda]
# PMOD JB
set_property -dict {PACKAGE_PIN W14 IOSTANDARD LVCMOS33} [get_ports jb_spi_cs0_n]
set_property -dict {PACKAGE_PIN Y14 IOSTANDARD LVCMOS33} [get_ports jb_spi_mosi]
set_property -dict {PACKAGE_PIN T11 IOSTANDARD LVCMOS33 PULLUP true} [get_ports jb_spi_miso]
set_property -dict {PACKAGE_PIN T10 IOSTANDARD LVCMOS33} [get_ports jb_spi_sck]
set_property -dict {PACKAGE_PIN V16 IOSTANDARD LVCMOS33} [get_ports jb_spi_cs1_n]

# Board I/O is slow and asynchronous to the SoC clock (buttons, switches, LEDs,
# UART <= 1 Mbaud, I2C <= 400 kHz, SPI <= 5 MHz, all oversampled or launched
# from SoC registers). No board-level I/O timing is claimed.
set_false_path -from [get_ports {btn[*] sw[*] ja_uart_rx ja_can_rx ja_i2c_scl ja_i2c_sda jb_spi_miso}]
set_false_path -to   [get_ports {led[*] led4_* led5_* ja_uart_tx ja_can_tx ja_i2c_scl ja_i2c_sda jb_spi_*}]

set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]

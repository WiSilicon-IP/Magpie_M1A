# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# PYNQ-Z2: 125 MHz sysclk, MMCM VCO 1000 MHz, SoC clock = 1000 / CLK_DIV MHz
set part xc7z020clg400-1
set top  pynq_z2_top
set vco_mhz 1000.0
set clk_pin u_bufg_clk/O

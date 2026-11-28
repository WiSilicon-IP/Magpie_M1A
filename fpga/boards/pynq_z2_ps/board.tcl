# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# PYNQ-Z2 as a PYNQ overlay: PS7 block design, SoC clock = FCLK_CLK0 50 MHz
set part        xc7z020clg400-1
set top         pynq_z2_ps_top
set board_part  tul.com.tw:pynq-z2:part0:1.0
set ps_bd       1
set vco_mhz     50.0
set clk_pin     u_ps/FCLK

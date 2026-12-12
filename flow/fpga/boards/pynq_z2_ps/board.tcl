# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# PYNQ-Z2 as a PYNQ overlay: PS7 block design, SoC clock = FCLK_CLK0 40 MHz
set part        xc7z020clg400-1
set top         pynq_z2_ps_top
set board_part  tul.com.tw:pynq-z2:part0:1.0
set ps_bd       1
set vco_mhz     40.0
# 40 MHz: the M1A v2.0 X-stage data-trigger -> redirect path misses 50 MHz on the -1 part (WNS -0.608 ns;
# the ASIC target is unaffected). MAGPIE_FCLK_MHZ overrides FCLK_CLK0.
if {[info exists ::env(MAGPIE_FCLK_MHZ)]} { set vco_mhz $::env(MAGPIE_FCLK_MHZ) }
set clk_pin     u_ps/FCLK

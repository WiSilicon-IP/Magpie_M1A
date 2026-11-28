# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
create_clock clk -period 10
create_reset resetn -value low
sim_run -stable
sim_save_reset

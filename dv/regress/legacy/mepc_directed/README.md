<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# mepc_directed

Port of phase_02_03_mepc_directed / gate_02_03_mepc_directed.
Checks: mepc WARL and five precise trap PCs and causes.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.

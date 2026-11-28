<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# msip_directed

Port of phase_03_14_msip_directed / gate_03_14_msip_directed_lockstep.
Checks: 12 Spike prefix commits; msip trap CSRs and resume; four IRQ-path signals observed both low and high.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
The Spike prefix and trap-event checker must also pass.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.

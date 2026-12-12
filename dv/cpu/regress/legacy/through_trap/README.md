<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# through_trap

Port of phase_03_12_through_trap / gate_03_12_through_trap_lockstep.
Checks: 7 Spike prefix commits; 23 total commits; two ecall handlers, CSR values and mret resumes.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
The Spike prefix and trap-event checker must also pass.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.

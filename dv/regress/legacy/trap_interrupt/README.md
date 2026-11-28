<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# trap_interrupt

Port of phase_02_00_trap_interrupt / gate_02_00_trap_interrupt.
Checks: 16-bit external IRQ entry, mepc=0x82, mcause and mret resume.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.

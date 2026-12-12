<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# trap_irq_lockstep

Port of phase_03_01_trap_irq_lockstep / gate_03_01_trap_irq_lockstep.
Checks: 13 Spike prefix commits, exact six IRQ/CSR events.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
The Spike prefix and trap-event checker must also pass.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.

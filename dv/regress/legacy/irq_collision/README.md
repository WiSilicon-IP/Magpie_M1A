<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# irq_collision

Port of phase_03_02_irq_collision / gate_03_02_irq_collision.
Checks: IRQ same-cycle and delayed pulse collision event counts, PCs and resume.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.

<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# csr_irq_cov

Port of phase_04_01_csr_irq_coverage / gate_04_01_csr_irq_coverage.
Checks: CSR read/write, counters, pending external IRQ, handler and mret.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.
legacy coverage-delta check superseded by dv/cpu/cov/vcs/merge_all.py

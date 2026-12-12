<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# csr_idu_residual

Port of phase_04_07_csr_idu_residual_coverage / gate_04_07_csr_idu_residual_coverage.
Checks: CSR high counters, mepc/mcause writes, unsupported CSR and IDU fence/branch decoding.
Firmware is rebuilt from source into $WORK where applicable.
The VCS testbench must finish with its directed checks passing.
VCS_EXTRA and SIM_EXTRA are supplied by the regression runner.
legacy coverage-delta check superseded by dv/cpu/cov/vcs/merge_all.py

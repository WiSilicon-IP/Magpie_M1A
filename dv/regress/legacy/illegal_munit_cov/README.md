<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# illegal_munit_cov

Port of legacy phase_04_04_illegal_munit_coverage and its gate.
Run `run.sh` with the legacy regression environment.
Firmware is rebuilt in WORK and the original directed testbench is run with VCS.
The testbench checks its M-unit marker and three illegal compressed cases.
The final PASS requires all checks in the runner to succeed.
Historical coverage deltas and unrelated benchmark gates are documented in the job report.
Case 1 uses reserved C.LUI x1,0 (0x6081); 0x6005 separately retires as a no-write HINT.
See RISC-V Unprivileged ISA, C extension 2.0, Integer Computational Instructions: https://docs.riscv.org/reference/isa/unpriv/c-st-ext.html

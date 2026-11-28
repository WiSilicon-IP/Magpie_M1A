<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# p18_core_bpras

Port of legacy phase_p18_core_bpras and its gate.
Run `run.sh` with the legacy regression environment.
Firmware is rebuilt in WORK and the original directed testbench is run with VCS.
Spike compares the retired instruction trace.
The final PASS requires all checks in the runner to succeed.
Historical coverage deltas and unrelated benchmark gates are documented in the job report.

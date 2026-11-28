<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# bp_way1

Port of legacy phase_03_15, gate_03_15.
Firmware is rebuilt in WORK.
VCS runs the original directed testbench.
The commit stream is compared per instruction with Spike.
The test passes only when simulation and lockstep pass.
Comparison includes every commit before the terminal store at PC 0x194; the DUT store and Spike access fault at 0x10000000 are checked separately.

<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# muldiv_hazard

Port of legacy phase_03_07, gate_03_07.
Firmware is rebuilt in WORK.
VCS runs the original directed testbench.
The commit stream is compared per instruction with Spike.
The test passes only when simulation and lockstep pass.

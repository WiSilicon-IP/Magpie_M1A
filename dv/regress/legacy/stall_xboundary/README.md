<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# stall_xboundary

Port of legacy phase_03_11, gate_03_11.
Firmware is rebuilt in WORK.
VCS runs the original directed testbench.
The commit stream is compared per instruction with Spike.
The test passes only when simulation and lockstep pass.

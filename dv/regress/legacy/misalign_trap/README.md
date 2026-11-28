<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Misaligned access traps

Port of phase_02_02_misalign and gate_02_02.
Builds firmware from source in WORK.
Checks precise load/store trap cause and value.
Checks aligned byte accesses and absence of misaligned bus requests.
Runs the original three Spike trap reference cases.

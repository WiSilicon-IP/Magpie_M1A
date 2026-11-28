<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Debug abstract register coverage

Adapted from `debug_mvd` (legacy MVD gate), with eight PMP entries.
Exercises DMI halt and single-step followed by per-bit walking-one and walking-zero
abstract GPR, machine CSR, debug CSR and PMP address accesses. Checks x0,
alignment, implemented control fields and read-only/unknown CSR values.
PASS requires all readbacks and the original debug-entry checks to match.

<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# tgl_amo_addr

New directed RV32A test based on the legacy PMP memory harness.
LR/SC and AMOADD walk the aligned 30-bit address through the aliased memory.
Each SC status, AMO old value and updated memory value is checked.
The final low-address LR clears the most significant reservation address bit.
The test passes on its expected tohost value, before the watchdog expires.

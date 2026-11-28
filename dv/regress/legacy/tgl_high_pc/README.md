<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# tgl_high_pc

New directed high-PC test based on the legacy PMP memory harness.
It executes through four high aliases with calls, returns, taken branches and ECALLs.
The trap handler checks the high mepc bits before returning with mret.
A result count and tohost value check execution; a watchdog catches hangs.
The aliased instruction memory is not duplicated into Spike, so this test is self-checking.

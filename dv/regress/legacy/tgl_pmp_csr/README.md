<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# tgl_pmp_csr

New directed coverage test based on the legacy PMP core harness, with eight entries.
It walks the PMP address CSRs and legal, unlocked configuration bits with read-back.
It checks TOR, NA4 and NAPOT accesses at a high aliased address and tests locks last.
Illegal/reserved configuration combinations and the lock bit are masked during the walk.
The test passes on the expected tohost value; all build products live in WORK.
`repro_lock_forward.S` and `repro_lock_forward.sh` isolate the locked CSR forwarding suspect.

<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# pmp_napot

New directed module-level test instantiates PMP_ENTRIES=8 and checks locked NAPOT read/write permissions and address boundaries, including all-ones pmpaddr and the full 4 GiB mask. It passes when every expected fault matches. It runs in WORK under the legacy VCS contract.

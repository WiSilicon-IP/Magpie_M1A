/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms. */
SECTIONS {
    .memory : {
        . = 0x000000;
        *(.init);
        . = ALIGN(4);
        *(.text);
        *(*);
        . = ALIGN(4);
        end = .;
    }
}

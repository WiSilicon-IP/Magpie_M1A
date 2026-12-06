/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * mem.c -- memcpy/memset for the freestanding ROM (the compiler emits calls
 * for structure copies even with -fno-builtin). */
#include <stddef.h>
#include <stdint.h>

void *memcpy(void *d, const void *s, size_t n) {
    uint8_t *dp = d; const uint8_t *sp = s;
    if ((((uintptr_t)dp | (uintptr_t)sp | n) & 3u) == 0) {
        uint32_t *dw = d; const uint32_t *sw = s;
        for (size_t i = 0; i < n / 4; i++) dw[i] = sw[i];
        return d;
    }
    for (size_t i = 0; i < n; i++) dp[i] = sp[i];
    return d;
}

void *memset(void *d, int c, size_t n) {
    uint8_t *dp = d;
    for (size_t i = 0; i < n; i++) dp[i] = (uint8_t)c;
    return d;
}

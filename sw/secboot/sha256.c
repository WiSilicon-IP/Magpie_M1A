/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * sha256.c -- message buffering and FIPS 180-4 padding; the block function
 * comes from a back-end (sha256_hw.c or sha256_sw.c). */
#include "sha256.h"

static uint32_t bswap(uint32_t x) {
    return (x >> 24) | ((x >> 8) & 0xFF00u) | ((x << 8) & 0xFF0000u) | (x << 24);
}

static void push(sha256_ctx *c, uint32_t w) {
    c->buf[c->nw++] = w;
    if (c->nw == 16) { sha256_block(c); c->nw = 0; }
}

void sha256_init(sha256_ctx *c) {
    c->nw = 0;
    c->bytes = 0;
    sha256_start(c);
}

void sha256_update_words(sha256_ctx *c, const uint32_t *p, uint32_t nbytes) {
    c->bytes += nbytes;
    for (uint32_t i = 0; i < nbytes / 4; i++) push(c, bswap(p[i]));   /* memory is LE */
}

void sha256_final(sha256_ctx *c, uint8_t out[32]) {
    uint32_t bits = c->bytes * 8;             /* images < 512 MB */
    push(c, 0x80000000u);
    while (c->nw != 14) push(c, 0);
    push(c, 0);
    push(c, bits);
    sha256_digest(c, out);
}

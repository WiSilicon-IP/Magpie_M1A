/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * sha256.h -- streaming SHA-256 used by the secure boot. Two back-ends:
 * sha256_hw.c (soc_sec hardware engine) and sha256_sw.c (portable C, host tests).
 * update() takes whole 32-bit words read from memory (data length multiple of 4). */
#ifndef MAGPIE_SHA256_H
#define MAGPIE_SHA256_H
#include <stdint.h>

typedef struct {
    uint32_t buf[16];     /* block being collected, big-endian word values */
    uint32_t nw;          /* words in buf */
    uint32_t bytes;       /* total message length */
    uint32_t h[8];        /* software back-end only */
} sha256_ctx;

void sha256_init(sha256_ctx *c);
void sha256_update_words(sha256_ctx *c, const uint32_t *p, uint32_t nbytes);
void sha256_final(sha256_ctx *c, uint8_t out[32]);
/* back-end: process c->buf as one block */
void sha256_block(sha256_ctx *c);
void sha256_start(sha256_ctx *c);
void sha256_digest(sha256_ctx *c, uint8_t out[32]);
#endif

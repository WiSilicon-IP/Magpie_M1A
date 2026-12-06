/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * sha256_hw.c -- SHA-256 block back-end on the soc_sec engine (APB slot 10).
 * Double buffering: the next block is written while the engine works. */
#include "sha256.h"
#include "secboot_hw.h"

void sha256_start(sha256_ctx *c) { c->h[0] = 1; /* INIT with the first block */ }

void sha256_block(sha256_ctx *c) {
    while (SEC_REG(SEC_STATUS) & SEC_STATUS_SHA_PEND) ;
    for (int i = 0; i < 16; i++) SEC_REG(SEC_SHA_MSG + 4 * i) = c->buf[i];
    SEC_REG(SEC_SHA_CTRL) = SEC_SHA_START | (c->h[0] ? SEC_SHA_INIT : 0);
    c->h[0] = 0;
}

void sha256_digest(sha256_ctx *c, uint8_t out[32]) {
    (void)c;
    while (SEC_REG(SEC_STATUS) & (SEC_STATUS_SHA_PEND | SEC_STATUS_SHA_BUSY)) ;
    for (int i = 0; i < 8; i++) {
        uint32_t h = SEC_REG(SEC_SHA_DIGEST + 4 * i);
        out[4 * i] = (uint8_t)(h >> 24); out[4 * i + 1] = (uint8_t)(h >> 16);
        out[4 * i + 2] = (uint8_t)(h >> 8); out[4 * i + 3] = (uint8_t)h;
    }
}

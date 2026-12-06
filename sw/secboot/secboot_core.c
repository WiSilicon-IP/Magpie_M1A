/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * secboot_core.c -- image checks shared by the ROM and the host test.
 * HSR: HSR-XIP-05 */
#include "secboot_core.h"
#include "p256.h"
#include "sha256.h"

static int eq32(const uint8_t *a, const uint8_t *b) {
    uint8_t d = 0;
    for (int i = 0; i < 32; i++) d |= a[i] ^ b[i];
    return d == 0;
}

int sb_verify(const sb_header_t *h, const uint8_t *image, const sb_policy_t *pol,
              uint32_t *entry_off, uint32_t *stage) {
    *stage = SB_ST_OTP;
    if (h->magic != SB_MAGIC) return SB_E_MAGIC;
    if (h->hdr_version != SB_HDR_VERSION || h->hdr_size != SB_HDR_SIZE ||
        h->image_size == 0 || (h->image_size & 3u) || h->image_size > SB_MAX_IMAGE ||
        h->entry_offset < SB_HDR_SIZE || (h->entry_offset & 1u) ||
        h->entry_offset - SB_HDR_SIZE >= h->image_size)
        return SB_E_FORMAT;
    *stage = SB_ST_HDR;
    if (h->image_version < pol->min_version) return SB_E_ROLLBACK;
    *entry_off = h->entry_offset;
    if (pol->allow_unsigned) { *stage = SB_ST_SIG; return SB_OK; }
    if (!(h->sig_types & SB_SIG_ECDSA_P256)) return SB_E_SIGTYPE;

    sha256_ctx c;
    uint8_t d[32];
    sha256_init(&c);                                   /* key hash = SHA-256(qx || qy) */
    sha256_update_words(&c, (const uint32_t *)h->ecdsa_qx, 64);
    sha256_final(&c, d);
    if (!eq32(d, pol->rot_hash)) return SB_E_KEY;
    *stage = SB_ST_KEY;

    sha256_init(&c);                                   /* signed range */
    sha256_update_words(&c, (const uint32_t *)h, SB_SIGNED_HDR);
    sha256_update_words(&c, (const uint32_t *)image, h->image_size);
    sha256_final(&c, d);
    *stage = SB_ST_HASH;

    if (p256_verify(d, h->ecdsa_qx, h->ecdsa_qy, h->ecdsa_r, h->ecdsa_s) != P256_OK)
        return SB_E_SIG;
    /* H-9 hook: LMS verification (SP 800-208) goes here when the OTP policy
     * requires it; ROM v1 does not check LMS. */
    *stage = SB_ST_SIG;
    return SB_OK;
}

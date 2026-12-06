/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms. */
#ifndef MAGPIE_SECBOOT_CORE_H
#define MAGPIE_SECBOOT_CORE_H
#include <stdint.h>
#include "image.h"

typedef struct {
    uint8_t  rot_hash[32];     /* OTP: SHA-256 of the ECDSA public key */
    uint32_t min_version;      /* OTP: anti-rollback minimum */
    int      allow_unsigned;   /* DEV lifecycle with a blank key hash only */
} sb_policy_t;

/* h: header copy (RAM); image: first byte after the header (flash).
 * Returns enum sb_err; *stage = last stage passed; *entry_off on success. */
int sb_verify(const sb_header_t *h, const uint8_t *image, const sb_policy_t *pol,
              uint32_t *entry_off, uint32_t *stage);
#endif

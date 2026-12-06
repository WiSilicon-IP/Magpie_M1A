/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 *
 * p256.h -- ECDSA P-256 signature verification (FIPS 186-5, SEC 1 v2).
 * First-party implementation for the Magpie secure-boot ROM. Verification
 * only: every input is public, so the code is not constant-time.
 * All byte strings are big-endian, 32 bytes each.
 */
#ifndef MAGPIE_P256_H
#define MAGPIE_P256_H
#include <stdint.h>

/* Returns 0 when (r, s) is a valid signature of the 32-byte message hash
 * under public key (qx, qy); a negative P256_E_* code otherwise. */
int p256_verify(const uint8_t hash[32], const uint8_t qx[32], const uint8_t qy[32],
                const uint8_t r[32], const uint8_t s[32]);

#define P256_OK          0
#define P256_E_RANGE    -1   /* r or s not in [1, n-1] */
#define P256_E_KEY      -2   /* public key not on the curve or not < p */
#define P256_E_INF      -3   /* u1*G + u2*Q is the point at infinity */
#define P256_E_MISMATCH -4   /* x(u1*G + u2*Q) mod n != r */
#endif

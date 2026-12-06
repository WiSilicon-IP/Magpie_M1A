/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 *
 * image.h -- Magpie secure-boot image header (format v1), 512 bytes at the
 * start of the flash image (XIP 0x3000_0000). Little-endian fields.
 *
 *   signed range = header bytes [0x000, 0x100) || image bytes that follow the
 *                  header ([0x200, 0x200 + image_size))
 *   ECDSA P-256 over SHA-256(signed range); the public key is in the header
 *   and SHA-256(qx || qy) must equal the OTP root-of-trust key hash.
 *   LMS (SP 800-208, quantum-resistant) is reserved: public key field in the
 *   signed header, signature stored after the image (lms_sig_offset/size).
 *   ROM v1 always requires ECDSA and does not check LMS yet (plan item H-9).
 */
#ifndef MAGPIE_SECBOOT_IMAGE_H
#define MAGPIE_SECBOOT_IMAGE_H
#include <stdint.h>

#define SB_MAGIC          0x4253314Du    /* "M1SB" */
#define SB_HDR_VERSION    1u
#define SB_HDR_SIZE       0x200u
#define SB_SIGNED_HDR     0x100u         /* header bytes covered by the signature */
#define SB_MAX_IMAGE      (0x01000000u - SB_HDR_SIZE)   /* 16 MB XIP window */

#define SB_SIG_ECDSA_P256 (1u << 0)
#define SB_SIG_LMS        (1u << 1)      /* reserved */

typedef struct {
    uint32_t magic;            /* 0x000 */
    uint16_t hdr_version;      /* 0x004 */
    uint16_t hdr_size;         /* 0x006 */
    uint32_t image_version;    /* 0x008 anti-rollback, >= OTP minimum */
    uint32_t image_size;       /* 0x00C bytes after the header, multiple of 4 */
    uint32_t entry_offset;     /* 0x010 entry point, from the header start */
    uint32_t sig_types;        /* 0x014 SB_SIG_* present in this image */
    uint32_t lms_sig_offset;   /* 0x018 from the header start (0 = none) */
    uint32_t lms_sig_size;     /* 0x01C */
    uint8_t  ecdsa_qx[32];     /* 0x020 */
    uint8_t  ecdsa_qy[32];     /* 0x040 */
    uint8_t  lms_pub[64];      /* 0x060 reserved: LMS public key (56 B used) */
    uint8_t  rsvd0[96];        /* 0x0A0 zero */
    uint8_t  ecdsa_r[32];      /* 0x100  -- not signed from here on -- */
    uint8_t  ecdsa_s[32];      /* 0x120 */
    uint8_t  rsvd1[192];       /* 0x140 */
} sb_header_t;

/* BOOT_STAT / BOOT_REC (soc_sec 0x008 / 0x00C) layout written by the ROM:
 *   [7:0] stage reached, [15:8] error code (0 = none), [16] verification
 *   skipped (DEV with blank OTP key hash), [31:24] 0xB5 marker. */
#define SB_REC(stage, err, skip) (0xB5000000u | ((uint32_t)(skip) << 16) | \
                                  ((uint32_t)(err) << 8) | (uint32_t)(stage))
enum sb_stage { SB_ST_START = 1, SB_ST_OTP = 2, SB_ST_HDR = 3, SB_ST_KEY = 4,
                SB_ST_HASH = 5, SB_ST_SIG = 6, SB_ST_JUMP = 7 };
enum sb_err { SB_OK = 0, SB_E_OTP_TIMEOUT = 1, SB_E_LC_BAD = 2, SB_E_MAGIC = 3,
              SB_E_FORMAT = 4, SB_E_ROLLBACK = 5, SB_E_KEY = 6, SB_E_SIG = 7,
              SB_E_SIGTYPE = 8, SB_E_TRAP = 9 };

typedef char sb_header_size_check[(sizeof(sb_header_t) == SB_HDR_SIZE) ? 1 : -1];
#endif

/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * secboot_hw.h -- addresses used by the secure-boot ROM (SoC resource map). */
#ifndef MAGPIE_SECBOOT_HW_H
#define MAGPIE_SECBOOT_HW_H
#include <stdint.h>

#define SEC_BASE              0x1000A000u      /* soc_sec, APB slot 10 */
#define XIP_REG_BASE          0x10008000u      /* xip_qspi registers, APB slot 8 */
#define XIP_BASE              0x30000000u      /* flash XIP window */
#define ROM_BASE              0x00000000u
#define ROM_SIZE              0x8000u          /* 32 KB (ROM_WORDS = 8192) */

#define SEC_REG(off)          (*(volatile uint32_t *)(SEC_BASE + (off)))
#define SEC_STATUS            0x000
#define SEC_CTRL              0x004
#define SEC_BOOT_STAT         0x008
#define SEC_BOOT_REC          0x00C
#define SEC_MIN_VERSION       0x010
#define SEC_ROT_HASH          0x020
#define SEC_SHA_CTRL          0x040
#define SEC_SHA_MSG           0x080
#define SEC_SHA_DIGEST        0x0C0
#define SEC_IPID              0xFFC

#define SEC_STATUS_LC_MASK    0x3u
#define SEC_LC_DEV            0u
#define SEC_LC_PROD           1u
#define SEC_LC_RMA            2u
#define SEC_STATUS_LC_BAD     (1u << 2)
#define SEC_STATUS_OTP_VALID  (1u << 3)
#define SEC_STATUS_SHA_BUSY   (1u << 16)
#define SEC_STATUS_SHA_PEND   (1u << 17)
#define SEC_CTRL_KEY_LOCK     (1u << 0)
#define SEC_CTRL_BOOT_LOCK    (1u << 1)
#define SEC_SHA_INIT          (1u << 0)
#define SEC_SHA_START         (1u << 1)
#endif

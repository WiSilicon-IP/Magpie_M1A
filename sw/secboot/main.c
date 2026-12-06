/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 *
 * main.c -- Magpie secure-boot ROM (magpie_soc_top SECURE = 1, RESET_PC in ROM).
 *   1. wait for OTP (soc_sec STATUS.OTP_VALID), read lifecycle, key hash, minimum version
 *   2. copy the image header from flash (XIP) to SRAM and check it
 *   3. SHA-256 (hardware) of the signed range, ECDSA P-256 verification
 *   4. record the result in BOOT_STAT (POR domain), set KEY_LOCK and BOOT_LOCK
 *   5. success: lock PMP (ROM no access, XIP registers read-only) and jump to
 *      the image entry from an SRAM trampoline; failure: safe state (WFI loop,
 *      interrupts off), the watchdog or a reset is the only way out.
 * HSR: HSR-XIP-05
 */
#include "secboot_core.h"
#include "secboot_hw.h"

#define OTP_TIMEOUT 1000000u

static sb_header_t hdr;                 /* header copy: checked and used from SRAM */
static uint32_t tramp[2];               /* SRAM trampoline: csrw pmpcfg0, a0 ; jr a1 */

static void rec(uint32_t stage, uint32_t err, uint32_t skip) {
    SEC_REG(SEC_BOOT_REC) = SB_REC(stage, err, skip);
}

__attribute__((noreturn)) void sb_fail(uint32_t stage, uint32_t err) {
    rec(stage, err, 0);
    SEC_REG(SEC_CTRL) = SEC_CTRL_KEY_LOCK | SEC_CTRL_BOOT_LOCK;
    __asm__ volatile("csrw mie, zero; csrci mstatus, 8");
    for (;;) __asm__ volatile("wfi");
}

/* traps in the ROM are failures (crt0 points mtvec here) */
__attribute__((noreturn)) void sb_trap(void) {
    sb_fail(SEC_REG(SEC_BOOT_STAT) & 0xFFu, SB_E_TRAP);
}

int main(void) {
    rec(SB_ST_START, 0, 0);
    uint32_t st, n = 0;
    while (!((st = SEC_REG(SEC_STATUS)) & SEC_STATUS_OTP_VALID))
        if (++n == OTP_TIMEOUT) sb_fail(SB_ST_START, SB_E_OTP_TIMEOUT);

    sb_policy_t pol;
    uint32_t any = 0;
    for (int i = 0; i < 8; i++) {
        uint32_t w = SEC_REG(SEC_ROT_HASH + 4 * i);   /* word 0 = most significant */
        any |= w;
        pol.rot_hash[4 * i] = (uint8_t)(w >> 24); pol.rot_hash[4 * i + 1] = (uint8_t)(w >> 16);
        pol.rot_hash[4 * i + 2] = (uint8_t)(w >> 8); pol.rot_hash[4 * i + 3] = (uint8_t)w;
    }
    pol.min_version = SEC_REG(SEC_MIN_VERSION);
    /* invalid lifecycle codes read as PROD: verification is always enforced then */
    pol.allow_unsigned = ((st & SEC_STATUS_LC_MASK) == SEC_LC_DEV) && !(st & SEC_STATUS_LC_BAD) && !any;
    rec(SB_ST_OTP, 0, 0);

    const uint32_t *src = (const uint32_t *)XIP_BASE;
    uint32_t *dst = (uint32_t *)&hdr;
    for (uint32_t i = 0; i < SB_HDR_SIZE / 4; i++) dst[i] = src[i];

    uint32_t entry_off = 0, stage = SB_ST_OTP;
    int err = sb_verify(&hdr, (const uint8_t *)(XIP_BASE + SB_HDR_SIZE), &pol, &entry_off, &stage);
    if (err) sb_fail(stage, (uint32_t)err);

    rec(SB_ST_JUMP, 0, (uint32_t)pol.allow_unsigned);
    SEC_REG(SEC_CTRL) = SEC_CTRL_KEY_LOCK | SEC_CTRL_BOOT_LOCK;

    /* PMP: entry 0 = ROM 32 KB NAPOT, locked, no access; entry 1 = XIP
     * registers 4 KB NAPOT, locked, read-only. pmpcfg0 is written from SRAM
     * because the ROM is no longer executable once entry 0 is locked. */
    __asm__ volatile("csrw pmpaddr0, %0" :: "r"((ROM_BASE >> 2) | ((ROM_SIZE >> 3) - 1)));
    __asm__ volatile("csrw pmpaddr1, %0" :: "r"((XIP_REG_BASE >> 2) | ((0x1000u >> 3) - 1)));
    tramp[0] = 0x3A051073u;              /* csrw pmpcfg0, a0 */
    tramp[1] = 0x00058067u;              /* jr   a1 */
    register uint32_t a0 __asm__("a0") = 0x9998u;   /* cfg1 = L|NAPOT|R, cfg0 = L|NAPOT */
    register uint32_t a1 __asm__("a1") = XIP_BASE + entry_off;
    register uint32_t a2 __asm__("a2") = (uint32_t)tramp;
    __asm__ volatile("fence.i\n\tjr a2" :: "r"(a0), "r"(a1), "r"(a2) : "memory");
    __builtin_unreachable();
}

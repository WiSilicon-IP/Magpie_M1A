/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * host_flow.c -- sb_verify on an image file: host_flow IMG ROTHASH_HEX MINVER ALLOW_UNSIGNED
 * prints "err=<n> stage=<n> entry=<hex>". */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../secboot_core.h"

static uint32_t img[(16u << 20) / 4];

int main(int argc, char **argv) {
    if (argc < 5) return 2;
    FILE *f = fopen(argv[1], "rb");
    if (!f) return 2;
    size_t n = fread(img, 1, sizeof img, f);
    fclose(f);
    if (n < SB_HDR_SIZE) { puts("err=-1"); return 0; }
    sb_policy_t pol;
    for (int i = 0; i < 32; i++) { unsigned v; sscanf(argv[2] + 2 * i, "%2x", &v); pol.rot_hash[i] = (uint8_t)v; }
    pol.min_version = (uint32_t)strtoul(argv[3], 0, 0);
    pol.allow_unsigned = atoi(argv[4]);
    sb_header_t h;
    memcpy(&h, img, sizeof h);
    uint32_t entry = 0, stage = 0;
    int err = sb_verify(&h, (const uint8_t *)img + SB_HDR_SIZE, &pol, &entry, &stage);
    printf("err=%d stage=%u entry=%x\n", err, stage, entry);
    return 0;
}

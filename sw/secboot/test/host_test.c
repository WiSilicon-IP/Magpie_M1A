/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * host_test.c -- run p256_verify on a vector file (gen_vectors.py) on the host. */
#include <stdio.h>
#include <string.h>
#include "../p256.h"

static int hex32(const char *s, uint8_t *o) {
    for (int i = 0; i < 32; i++) { unsigned v; if (sscanf(s + 2 * i, "%2x", &v) != 1) return -1; o[i] = (uint8_t)v; }
    return 0;
}

int main(int argc, char **argv) {
    FILE *f = fopen(argc > 1 ? argv[1] : "p256_vectors.txt", "r");
    if (!f) { puts("FAIL no vector file"); return 1; }
    char h[65], x[65], y[65], r[65], s[65];
    int exp, n = 0, bad = 0;
    while (fscanf(f, "%d %64s %64s %64s %64s %64s", &exp, h, x, y, r, s) == 6) {
        uint8_t H[32], X[32], Y[32], R[32], S[32];
        hex32(h, H); hex32(x, X); hex32(y, Y); hex32(r, R); hex32(s, S);
        int rc = p256_verify(H, X, Y, R, S);
        if ((rc == 0) != exp) { bad++; printf("FAIL case %d rc %d expect %d\n", n, rc, exp); }
        n++;
    }
    printf("%s p256 host_test cases=%d fail=%d\n", (bad || !n) ? "FAIL" : "PASS", n, bad);
    return bad != 0;
}

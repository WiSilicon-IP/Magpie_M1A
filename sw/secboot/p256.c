/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 *
 * p256.c -- ECDSA P-256 verification. First-party design from FIPS 186-5,
 * SEC 1 v2 and the explicit-formulas descriptions of Jacobian doubling
 * (a = -3) and mixed addition.
 *   numbers : 8 x 32-bit words, little-endian word order
 *   field   : Montgomery form (R = 2^256), CIOS multiplication; the same
 *             routine serves the prime p and the group order n
 *   inverse : Fermat, a^(m-2)
 *   scalar  : u1*G + u2*Q with Shamir's trick (one shared doubling chain)
 */
#include "p256.h"

typedef uint32_t bn[8];

typedef struct {
    const uint32_t *m;
    uint32_t m0inv;      /* -m^-1 mod 2^32 */
    bn r2;               /* R^2 mod m */
    bn one;              /* R mod m (1 in Montgomery form) */
} modctx;

static const bn P = {0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 0x00000000,
                     0x00000000, 0x00000000, 0x00000001, 0xFFFFFFFF};
static const bn N = {0xFC632551, 0xF3B9CAC2, 0xA7179E84, 0xBCE6FAAD,
                     0xFFFFFFFF, 0xFFFFFFFF, 0x00000000, 0xFFFFFFFF};
static const bn B = {0x27D2604B, 0x3BCE3C3E, 0xCC53B0F6, 0x651D06B0,
                     0x769886BC, 0xB3EBBD55, 0xAA3A93E7, 0x5AC635D8};
static const bn GX = {0xD898C296, 0xF4A13945, 0x2DEB33A0, 0x77037D81,
                      0x63A440F2, 0xF8BCE6E5, 0xE12C4247, 0x6B17D1F2};
static const bn GY = {0x37BF51F5, 0xCBB64068, 0x6B315ECE, 0x2BCE3357,
                      0x7C0F9E16, 0x8EE7EB4A, 0xFE1A7F9B, 0x4FE342E2};

/* ------------------------------------------------------------ plain bignum */
static void bn_copy(bn r, const bn a) { for (int i = 0; i < 8; i++) r[i] = a[i]; }
static void bn_zero(bn r) { for (int i = 0; i < 8; i++) r[i] = 0; }
static int bn_is_zero(const bn a) {
    uint32_t x = 0;
    for (int i = 0; i < 8; i++) x |= a[i];
    return x == 0;
}
static int bn_cmp(const bn a, const bn b) {
    for (int i = 7; i >= 0; i--) {
        if (a[i] > b[i]) return 1;
        if (a[i] < b[i]) return -1;
    }
    return 0;
}
static uint32_t bn_add(bn r, const bn a, const bn b) {
    uint64_t c = 0;
    for (int i = 0; i < 8; i++) { c += (uint64_t)a[i] + b[i]; r[i] = (uint32_t)c; c >>= 32; }
    return (uint32_t)c;
}
static uint32_t bn_sub(bn r, const bn a, const bn b) {
    int64_t c = 0;
    for (int i = 0; i < 8; i++) { c += (int64_t)a[i] - b[i]; r[i] = (uint32_t)c; c >>= 32; }
    return (uint32_t)(c & 1);
}
static void bn_from_be(bn r, const uint8_t *s) {
    for (int i = 0; i < 8; i++) {
        const uint8_t *p = s + 28 - 4 * i;
        r[i] = ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
    }
}
static int bn_bit(const bn a, int i) { return (a[i >> 5] >> (i & 31)) & 1; }

/* ------------------------------------------------------------ modular */
static void mod_add(bn r, const bn a, const bn b, const modctx *c) {
    uint32_t carry = bn_add(r, a, b);
    if (carry || bn_cmp(r, c->m) >= 0) bn_sub(r, r, c->m);
}
static void mod_sub(bn r, const bn a, const bn b, const modctx *c) {
    if (bn_sub(r, a, b)) bn_add(r, r, c->m);
}
/* r = a * b * R^-1 mod m, a, b < m (CIOS) */
static void mont_mul(bn r, const bn a, const bn b, const modctx *c) {
    uint32_t t[10] = {0};
    for (int i = 0; i < 8; i++) {
        uint64_t cy = 0;
        for (int j = 0; j < 8; j++) {
            cy += (uint64_t)a[j] * b[i] + t[j];
            t[j] = (uint32_t)cy; cy >>= 32;
        }
        cy += t[8]; t[8] = (uint32_t)cy; t[9] = (uint32_t)(cy >> 32);
        uint32_t q = t[0] * c->m0inv;
        cy = ((uint64_t)q * c->m[0] + t[0]) >> 32;
        for (int j = 1; j < 8; j++) {
            cy += (uint64_t)q * c->m[j] + t[j];
            t[j - 1] = (uint32_t)cy; cy >>= 32;
        }
        cy += t[8]; t[7] = (uint32_t)cy; t[8] = t[9] + (uint32_t)(cy >> 32);
    }
    for (int i = 0; i < 8; i++) r[i] = t[i];
    if (t[8] || bn_cmp(r, c->m) >= 0) bn_sub(r, r, c->m);
}
static void mod_init(modctx *c, const uint32_t *m) {
    c->m = m;
    uint32_t inv = 1;                       /* Newton: inv = m0^-1 mod 2^32 */
    for (int i = 0; i < 5; i++) inv *= 2 - m[0] * inv;
    c->m0inv = (uint32_t)0 - inv;
    bn_zero(c->r2); c->r2[0] = 1;           /* R^2 mod m by 512 doublings of 1 */
    for (int i = 0; i < 512; i++) mod_add(c->r2, c->r2, c->r2, c);
    bn one; bn_zero(one); one[0] = 1;
    mont_mul(c->one, one, c->r2, c);
}
static void to_mont(bn r, const bn a, const modctx *c) { mont_mul(r, a, c->r2, c); }
static void from_mont(bn r, const bn a, const modctx *c) {
    bn one; bn_zero(one); one[0] = 1;
    mont_mul(r, a, one, c);
}
/* r = a^(m-2) (Montgomery in and out) */
static void mont_inv(bn r, const bn a, const modctx *c) {
    bn e, two, acc;
    bn_zero(two); two[0] = 2;
    bn_sub(e, c->m, two);
    bn_copy(acc, c->one);
    for (int i = 255; i >= 0; i--) {
        mont_mul(acc, acc, acc, c);
        if (bn_bit(e, i)) mont_mul(acc, acc, a, c);
    }
    bn_copy(r, acc);
}

/* ------------------------------------------------------------ curve */
typedef struct { bn x, y, z; } jpt;         /* Jacobian, Montgomery form; z = 0 is infinity */
typedef struct { bn x, y; } apt;            /* affine, Montgomery form */

static modctx fp, fn;

/* dbl-2001-b, a = -3 */
static void pt_dbl(jpt *r, const jpt *p) {
    bn delta, gamma, beta, alpha, t1, t2;
    if (bn_is_zero(p->z)) { *r = *p; return; }
    mont_mul(delta, p->z, p->z, &fp);
    mont_mul(gamma, p->y, p->y, &fp);
    mont_mul(beta, p->x, gamma, &fp);
    mod_sub(t1, p->x, delta, &fp);
    mod_add(t2, p->x, delta, &fp);
    mont_mul(alpha, t1, t2, &fp);
    mod_add(t1, alpha, alpha, &fp);
    mod_add(alpha, t1, alpha, &fp);                 /* alpha = 3(X-d)(X+d) */
    mod_add(t1, p->y, p->z, &fp);
    mont_mul(t1, t1, t1, &fp);
    mod_sub(t1, t1, gamma, &fp);
    mod_sub(r->z, t1, delta, &fp);                  /* Z3 = (Y+Z)^2 - g - d */
    mod_add(beta, beta, beta, &fp);
    mod_add(beta, beta, beta, &fp);                 /* 4 beta */
    mont_mul(t1, alpha, alpha, &fp);
    mod_add(t2, beta, beta, &fp);
    mod_sub(r->x, t1, t2, &fp);                     /* X3 = a^2 - 8 beta */
    mod_sub(t1, beta, r->x, &fp);
    mont_mul(t1, alpha, t1, &fp);
    mont_mul(gamma, gamma, gamma, &fp);
    mod_add(gamma, gamma, gamma, &fp);
    mod_add(gamma, gamma, gamma, &fp);
    mod_add(gamma, gamma, gamma, &fp);              /* 8 gamma^2 */
    mod_sub(r->y, t1, gamma, &fp);
}

/* madd-2007-bl: r = p + q, q affine */
static void pt_madd(jpt *r, const jpt *p, const apt *q) {
    bn z1z1, u2, s2, h, hh, i, j, rr, v, t;
    if (bn_is_zero(p->z)) {
        bn_copy(r->x, q->x); bn_copy(r->y, q->y); bn_copy(r->z, fp.one);
        return;
    }
    mont_mul(z1z1, p->z, p->z, &fp);
    mont_mul(u2, q->x, z1z1, &fp);
    mont_mul(s2, q->y, p->z, &fp);
    mont_mul(s2, s2, z1z1, &fp);
    mod_sub(h, u2, p->x, &fp);
    mod_sub(rr, s2, p->y, &fp);
    if (bn_is_zero(h)) {
        if (bn_is_zero(rr)) { pt_dbl(r, p); return; }
        bn_zero(r->x); bn_zero(r->y); bn_zero(r->z);    /* p = -q */
        return;
    }
    mod_add(rr, rr, rr, &fp);
    mont_mul(hh, h, h, &fp);
    mod_add(i, hh, hh, &fp);
    mod_add(i, i, i, &fp);
    mont_mul(j, h, i, &fp);
    mont_mul(v, p->x, i, &fp);
    jpt o;
    mont_mul(t, rr, rr, &fp);
    mod_sub(t, t, j, &fp);
    mod_sub(t, t, v, &fp);
    mod_sub(o.x, t, v, &fp);                        /* X3 = r^2 - J - 2V */
    mod_sub(t, v, o.x, &fp);
    mont_mul(t, rr, t, &fp);
    mont_mul(j, p->y, j, &fp);
    mod_add(j, j, j, &fp);
    mod_sub(o.y, t, j, &fp);                        /* Y3 = r(V-X3) - 2 Y1 J */
    mod_add(t, p->z, h, &fp);
    mont_mul(t, t, t, &fp);
    mod_sub(t, t, z1z1, &fp);
    mod_sub(o.z, t, hh, &fp);                       /* Z3 = (Z1+H)^2 - Z1Z1 - HH */
    *r = o;
}

static int pt_to_affine(apt *r, const jpt *p) {
    bn zi, zi2;
    if (bn_is_zero(p->z)) return -1;
    mont_inv(zi, p->z, &fp);
    mont_mul(zi2, zi, zi, &fp);
    mont_mul(r->x, p->x, zi2, &fp);
    mont_mul(zi2, zi2, zi, &fp);
    mont_mul(r->y, p->y, zi2, &fp);
    return 0;
}

/* y^2 == x^3 - 3x + b, coordinates < p (plain form in, checked in Montgomery form) */
static int on_curve(const bn x, const bn y) {
    bn xm, ym, l, r, t, bm;
    if (bn_cmp(x, P) >= 0 || bn_cmp(y, P) >= 0) return 0;
    to_mont(xm, x, &fp); to_mont(ym, y, &fp); to_mont(bm, B, &fp);
    mont_mul(l, ym, ym, &fp);
    mont_mul(r, xm, xm, &fp);
    mont_mul(r, r, xm, &fp);
    mod_add(t, xm, xm, &fp);
    mod_add(t, t, xm, &fp);
    mod_sub(r, r, t, &fp);
    mod_add(r, r, bm, &fp);
    return bn_cmp(l, r) == 0;
}

int p256_verify(const uint8_t hash[32], const uint8_t qx[32], const uint8_t qy[32],
                const uint8_t rb[32], const uint8_t sb[32]) {
    bn r, s, e, x, y, w, u1, u2, t;
    mod_init(&fp, P);
    mod_init(&fn, N);
    bn_from_be(r, rb); bn_from_be(s, sb); bn_from_be(e, hash);
    if (bn_is_zero(r) || bn_is_zero(s) || bn_cmp(r, N) >= 0 || bn_cmp(s, N) >= 0)
        return P256_E_RANGE;
    bn_from_be(x, qx); bn_from_be(y, qy);
    if (!on_curve(x, y)) return P256_E_KEY;
    if (bn_cmp(e, N) >= 0) bn_sub(e, e, N);

    to_mont(t, s, &fn);
    mont_inv(w, t, &fn);                     /* w = s^-1 * R mod n */
    mont_mul(u1, e, w, &fn);                 /* u1 = e / s mod n (plain) */
    mont_mul(u2, r, w, &fn);                 /* u2 = r / s mod n (plain) */

    apt tab[4];                              /* 1 = G, 2 = Q, 3 = G + Q */
    to_mont(tab[1].x, GX, &fp); to_mont(tab[1].y, GY, &fp);
    to_mont(tab[2].x, x, &fp);  to_mont(tab[2].y, y, &fp);
    jpt acc, g;
    bn_copy(g.x, tab[1].x); bn_copy(g.y, tab[1].y); bn_copy(g.z, fp.one);
    pt_madd(&acc, &g, &tab[2]);
    int has3 = pt_to_affine(&tab[3], &acc) == 0;     /* Q = -G gives infinity */

    bn_zero(acc.x); bn_zero(acc.y); bn_zero(acc.z);
    for (int i = 255; i >= 0; i--) {
        pt_dbl(&acc, &acc);
        int sel = bn_bit(u1, i) | (bn_bit(u2, i) << 1);
        if (sel == 3 && !has3) continue;             /* G + Q = infinity adds nothing */
        if (sel) pt_madd(&acc, &acc, &tab[sel]);
    }
    apt res;
    if (pt_to_affine(&res, &acc)) return P256_E_INF;
    from_mont(t, res.x, &fp);
    if (bn_cmp(t, N) >= 0) bn_sub(t, t, N);
    return bn_cmp(t, r) == 0 ? P256_OK : P256_E_MISMATCH;
}

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text.init
.globl _start
_start:
li s0, 4
li s1, 30
li s2, 1
loop:
li t0, 0x3000
xor t0, t0, s0
lr.w t1, (t0)
li t2, 7
sc.w t3, t2, (t0)
bnez t3, fail
amoadd.w t4, t2, (t0)
li t5, 7
bne t4, t5, fail
lw t4, 0(t0)
li t5, 14
bne t4, t5, fail
slli s0, s0, 1
addi s1, s1, -1
bnez s1, loop
li t0, 0x3000
lr.w t1, (t0)

pass: li t0, 1; li t1, 0x3f0; sw t0, 0(t1)
fail: li t0, 2; li t1, 0x3f0; sw t0, 0(t1)
1: j 1b

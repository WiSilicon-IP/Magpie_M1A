// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// LR/SC forward progress with a stale branch-predictor entry (lane/fault, errata candidate).
// 1. A BNEZ at patch_site is executed taken three times: the BTB learns "taken".
// 2. The code at patch_site is replaced by LR.W (store + fence.i), as a loader / overlay /
//    self-modifying program would do. fence.i does not touch the predictor.
// 3. A constrained LR/SC retry loop runs at patch_site. The A extension guarantees that it
//    eventually succeeds. Expected: pass on the first or second attempt.
//    Failure code 0x77 = the SC failed 40 times in a row (no forward progress).
// XFAIL-REAL: ERRATA-0029 (LR/SC livelock with stale BTB entry), fix planned for v1.4 (v1.3c folded into v1.4)
    .option norvc
    .section .init
    .globl _start
_start:
    la   s0, data_word
    la   s1, patch_site
    li   t5, 0x5a
    li   t0, 4
    li   t3, 40          // retry budget
    li   a0, 0           // patched flag
train:
    addi t0, t0, -1
patch_site:
    bnez t0, train       // later replaced by: lr.w t1, (s0)
    sc.w t4, t5, (s0)
    bnez t4, loop_head
    j    check
loop_head:
    bnez a0, 1f
    li   a0, 1
    li   t6, 0x1004232f  // lr.w t1, (s0)
    sw   t6, 0(s1)
    fence.i
1:  addi t3, t3, -1
    beqz t3, fail_livelock
    j    patch_site
check:
    lw   t1, 0(s0)
    li   t2, 0x5a
    bne  t1, t2, fail_value
pass:
    li   t0, 1
    li   t1, 0x3f0
    sw   t0, 0(t1)
2:  j    2b
fail_livelock:
    li   t0, 0x77
    j    fail
fail_value:
    li   t0, 0x78
fail:
    li   t1, 0x3f0
    sw   t0, 0(t1)
3:  j    3b
    .balign 16
data_word:
    .word 0

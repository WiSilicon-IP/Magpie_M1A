// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
 .option norvc
.section .text.init
.globl _start
_start:
 la s0, word
 li t0, 9
 sw t0, 0(s0)
 lr.w t1, (s0)
 li t2, 17
 sw t2, 0(s0)
 sc.w t3, t0, (s0)
 beqz t3, fail
 lw t4, 0(s0)
 bne t4, t2, fail
 li t0, 1
 j done
fail: li t0, 2
done: li t1, 0x3f0
 sw t0, 0(t1)
1: j 1b
.align 2
word: .word 0

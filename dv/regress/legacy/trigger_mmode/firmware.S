// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
 .option norvc
.section .text.init
.globl _start
_start:
 li t0, 3
 csrw 0x7a0, t0
 nop
 nop
 nop
 li t0, 4
 csrw 0x7a0, t0
 nop
 nop
 nop
 csrr t1, 0x7a0
 li t2, 3
 bne t1, t2, fail
 csrr t1, 0x7a4
 li t2, 64
 bne t1, t2, fail
 csrw 0x7a4, zero
 nop
 nop
 nop
 csrr t1, 0x7a4
 li t2, 64
 bne t1, t2, fail
 li t0, 0x12345678
 csrw 0x7a2, t0
 nop
 nop
 nop
 csrr t1, 0x7a2
 bne t0, t1, fail
 li t0, 0x50000000
 csrw 0x7a1, t0
 nop
 nop
 nop
 csrr t1, 0x7a1
 bnez t1, fail
 li t0, 0x680f3fc7
 csrw 0x7a1, t0
 nop
 nop
 nop
 csrr t1, 0x7a1
 li t2, 0x68070043
 bne t1, t2, fail
 li t0, 0x60000042
 csrw 0x7a1, t0
 nop
 nop
 nop
 la t0, word
 csrw 0x7a2, t0
 nop
 nop
 nop
 li t1, 55
 sw t1, 0(t0)
 lw t2, 0(t0)
 bne t1, t2, fail
 csrr t1, 0x7a1
 li t2, 0x60000042
 bne t1, t2, fail
 // RTL-SUSPECT: action 0 is not enabled by slot_enabled; observe no trap.
 csrw 0x7a0, zero
 nop
 nop
 nop
 la t0, execute_target
 csrw 0x7a2, t0
 nop
 nop
 nop
 li t0, 0x60000044
 csrw 0x7a1, t0
 nop
 nop
 nop
execute_target:
 nop
 csrr t1, 0x7a1
 li t2, 0x60000044
 bne t1, t2, fail
 li t0, 1
 j done
fail: li t0, 2
done: li t1, 0x3f0
 sw t0, 0(t1)
1: j 1b
.align 2
word: .word 0

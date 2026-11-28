// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
    .option norvc
    .section .init
    .globl _start
_start:
    la t0, trap_handler
    csrw mtvec, t0
    la s0, data_word
    li t0, 3
    sw t0, 0(s0)
    li t2, -5
    amomin.w t1, t2, (s0)
    bne t1, t0, fail
    lw t3, 0(s0)
    bne t3, t2, fail
    li t0, -5
    sw t0, 0(s0)
    li t2, 3
    amomax.w t1, t2, (s0)
    bne t1, t0, fail
    lw t3, 0(s0)
    bne t3, t2, fail
    li t0, 1
    sw t0, 0(s0)
    li t2, -1
    amominu.w t1, t2, (s0)
    bne t1, t0, fail
    lw t3, 0(s0)
    bne t3, t0, fail
    li t0, -1
    sw t0, 0(s0)
    li t2, 1
    amomaxu.w t1, t2, (s0)
    bne t1, t0, fail
    lw t3, 0(s0)
    bne t3, t0, fail
    li t0, 17
    sw t0, 0(s0)
    sw t0, 4(s0)
    lr.w t1, (s0)
    addi t4, s0, 4
    sc.w t3, t2, (t4)
    beqz t3, fail
    lw t3, 4(s0)
    bne t3, t0, fail
    lr.w t1, (s0)
    sw t2, 0(s0)
    sc.w t3, t0, (s0)
    beqz t3, fail
    lw t3, 0(s0)
    bne t3, t2, fail
    lr.w t1, (s0)
    sw t0, 4(s0)
    addi t4, zero, 9
    sc.w t3, t4, (s0)
    bnez t3, fail
    lw t3, 0(s0)
    bne t3, t4, fail
    li s1, 0
    addi t0, s0, 2
    amoswap.w t1, t2, (t0)
    j fail
resume:
    li t0, 1
    bne s1, t0, fail
    li t0, 1
    li t1, 0x3f0
    sw t0, 0(t1)
1:  j 1b
fail:
    li t0, 2
    li t1, 0x3f0
    sw t0, 0(t1)
1:  j 1b
trap_handler:
    csrr t0, mcause
    li t1, 6
    bne t0, t1, fail
    csrr t0, mtval
    addi t1, s0, 2
    bne t0, t1, fail
    la t0, resume
    csrw mepc, t0
    li s1, 1
    mret
    .balign 4
data_word: .word 0, 0

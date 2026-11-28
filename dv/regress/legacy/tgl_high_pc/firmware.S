// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text.init
.globl _start
_start:
li sp, 0x3e00
li s2, 0
la s0, high_loop
li s1, 0xaaaa8000
add s1, s1, s0
jalr ra, s1, 0
li s1, 0x55554000
add s1, s1, s0
jalr ra, s1, 0
li s1, 0xffffc000
add s1, s1, s0
jalr ra, s1, 0
li s1, 0x80000000
add s1, s1, s0
jalr ra, s1, 0
li t0, 12
bne s2, t0, fail
j pass
high_loop:
addi sp, sp, -16
sw ra, 0(sp)
li s3, 3
1: jal ra, subroutine
addi s3, s3, -1
bnez s3, 1b
auipc t0, 0
la t1, trap_handler
li t2, 0xffffc000
and t2, t0, t2
add t1, t1, t2
csrw mtvec, t1
ecall
lw ra, 0(sp)
addi sp, sp, 16
ret
subroutine: addi s2, s2, 1; ret
trap_handler:
csrr t0, mcause
li t1, 11
bne t0, t1, fail
csrr t0, mepc
xor t1, t0, s1
li t2, 0xffffc000
and t1, t1, t2
bnez t1, fail
addi t0, t0, 4
csrw mepc, t0
mret

pass: li t0, 1; li t1, 0x3f0; sw t0, 0(t1)
fail: li t0, 2; li t1, 0x3f0; sw t0, 0(t1)
1: j 1b

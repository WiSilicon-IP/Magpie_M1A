// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text.init
.globl _start
_start:
 la t0, handler
 csrw mtvec, t0
 la ra, after_cross
 .balign 4
 .2byte 0x0001
 .4byte 0x80820013
 .2byte 0x8082
after_cross:
 .word 0x7b200073
 li t0, 0x3f0
 li t1, 1
 sw t1, 0(t0)
1: j 1b
handler:
 csrr t0, mcause
 li t1, 2
 bne t0, t1, fail
 csrr t0, mepc
 addi t0, t0, 4
 csrw mepc, t0
 mret
fail:
 li t0, 0x3f0
 li t1, 2
 sw t1, 0(t0)
 j fail

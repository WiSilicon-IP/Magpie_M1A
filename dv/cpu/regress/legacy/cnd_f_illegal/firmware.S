// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text.init
.globl _start
_start:
 la t0, handler
 csrw mtvec, t0
 li s0, 0
 // Invalid JALR funct3=1, rd=x0, rs1=x1.
 .word 0x00009067
 // DRET outside debug mode is illegal.
 .word 0x7b200073
 li t0, 2
 bne s0, t0, fail
 li t0, 1
 j done
fail:
 li t0, 2
done:
 li t1, 0x3f0
 sw t0, 0(t1)
1: j 1b
.align 2
handler:
 csrr t0, mcause
 li t1, 2
 bne t0, t1, fail
 csrr t0, mepc
 addi t0, t0, 4
 csrw mepc, t0
 addi s0, s0, 1
 mret

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .init
.global _start
_start:
li t0, 0x80
li t1, 0x08
csrw mscratch, zero
csrrs t2, mscratch, t0
csrrs t3, mscratch, t1
csrrc t4, mscratch, t0
csrr t5, mscratch
csrrw t6, mscratch, t0
csrr t3, mscratch
csrw mscratch, zero
csrrs t2, mscratch, t0
nop
csrrs t3, mscratch, t1
csrrc t4, mscratch, t0
nop
csrr t5, mscratch
csrrw t6, mscratch, t0
csrr t3, mscratch
csrw mscratch, zero
csrrs t2, mscratch, t0
nop
nop
csrrs t3, mscratch, t1
csrrc t4, mscratch, t0
nop
nop
csrr t5, mscratch
csrrw t6, mscratch, t0
csrr t3, mscratch
csrw mtvec, zero
csrrs t2, mtvec, t0
csrrs t3, mtvec, t1
csrrc t4, mtvec, t0
csrr t5, mtvec
csrrw t6, mtvec, t0
csrr t3, mtvec
csrw mtvec, zero
csrrs t2, mtvec, t0
nop
csrrs t3, mtvec, t1
csrrc t4, mtvec, t0
nop
csrr t5, mtvec
csrrw t6, mtvec, t0
csrr t3, mtvec
csrw mtvec, zero
csrrs t2, mtvec, t0
nop
nop
csrrs t3, mtvec, t1
csrrc t4, mtvec, t0
nop
nop
csrr t5, mtvec
csrrw t6, mtvec, t0
csrr t3, mtvec
csrw mie, zero
csrrs t2, mie, t0
csrrs t3, mie, t1
csrrc t4, mie, t0
csrr t5, mie
csrrw t6, mie, t0
csrr t3, mie
csrw mie, zero
csrrs t2, mie, t0
nop
csrrs t3, mie, t1
csrrc t4, mie, t0
nop
csrr t5, mie
csrrw t6, mie, t0
csrr t3, mie
csrw mie, zero
csrrs t2, mie, t0
nop
nop
csrrs t3, mie, t1
csrrc t4, mie, t0
nop
nop
csrr t5, mie
csrrw t6, mie, t0
csrr t3, mie
csrw mepc, zero
csrrs t2, mepc, t0
csrrs t3, mepc, t1
csrrc t4, mepc, t0
csrr t5, mepc
csrrw t6, mepc, t0
csrr t3, mepc
csrw mepc, zero
csrrs t2, mepc, t0
nop
csrrs t3, mepc, t1
csrrc t4, mepc, t0
nop
csrr t5, mepc
csrrw t6, mepc, t0
csrr t3, mepc
csrw mepc, zero
csrrs t2, mepc, t0
nop
nop
csrrs t3, mepc, t1
csrrc t4, mepc, t0
nop
nop
csrr t5, mepc
csrrw t6, mepc, t0
csrr t3, mepc
csrw mcause, zero
csrrs t2, mcause, t0
csrrs t3, mcause, t1
csrrc t4, mcause, t0
csrr t5, mcause
csrrw t6, mcause, t0
csrr t3, mcause
csrw mcause, zero
csrrs t2, mcause, t0
nop
csrrs t3, mcause, t1
csrrc t4, mcause, t0
nop
csrr t5, mcause
csrrw t6, mcause, t0
csrr t3, mcause
csrw mcause, zero
csrrs t2, mcause, t0
nop
nop
csrrs t3, mcause, t1
csrrc t4, mcause, t0
nop
nop
csrr t5, mcause
csrrw t6, mcause, t0
csrr t3, mcause
csrw mtval, zero
csrrs t2, mtval, t0
csrrs t3, mtval, t1
csrrc t4, mtval, t0
csrr t5, mtval
csrrw t6, mtval, t0
csrr t3, mtval
csrw mtval, zero
csrrs t2, mtval, t0
nop
csrrs t3, mtval, t1
csrrc t4, mtval, t0
nop
csrr t5, mtval
csrrw t6, mtval, t0
csrr t3, mtval
csrw mtval, zero
csrrs t2, mtval, t0
nop
nop
csrrs t3, mtval, t1
csrrc t4, mtval, t0
nop
nop
csrr t5, mtval
csrrw t6, mtval, t0
csrr t3, mtval
ebreak

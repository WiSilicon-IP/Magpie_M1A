// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
 .option norvc
.section .text.init
.globl _start
.macro probe csr, value, expected, gap, slot
 li t0, \value
 csrw \csr, t0
 .rept \gap
 nop
 .endr
 csrr t1, \csr
 li t2, \expected
 li t3, (0x800 + 4 * \slot)
 sw t1, 0(t3)
 bne t1, t2, fail
.endm
_start:
 probe tselect, 1, 1, 0, 0
 probe tdata1, 0, 0, 0, 1
 probe tdata2, 0x12345678, 0x12345678, 0, 2
 probe pmpcfg0, 0, 0, 0, 3
 probe pmpaddr0, 0x12345, 0x12345, 0, 4
 probe tselect, 1, 1, 1, 6
 probe tdata1, 0, 0, 1, 7
 probe tdata2, 0x12345678, 0x12345678, 1, 8
 probe pmpcfg0, 0, 0, 1, 9
 probe pmpaddr0, 0x12345, 0x12345, 1, 10
 probe tselect, 1, 1, 2, 12
 probe tdata1, 0, 0, 2, 13
 probe tdata2, 0x12345678, 0x12345678, 2, 14
 probe pmpcfg0, 0, 0, 2, 15
 probe pmpaddr0, 0x12345, 0x12345, 2, 16
 probe tselect, 1, 1, 3, 18
 probe tdata1, 0, 0, 3, 19
 probe tdata2, 0x12345678, 0x12345678, 3, 20
 probe pmpcfg0, 0, 0, 3, 21
 probe pmpaddr0, 0x12345, 0x12345, 3, 22
 # Reserved SYSTEM funct3=100 is decoded as a CSR by this implementation.
 # Observe its forwarding behavior; do not claim it is a legal instruction.
 li t0, 0x55
 .word 0x3402c073
 csrr t1, mscratch
 li t3, 0x860
 sw t1, 0(t3)
 li t0, 1
 j done
fail:
 li t0, 2
done:
 li t1, 0x3f0
 sw t0, 0(t1)
1: j 1b

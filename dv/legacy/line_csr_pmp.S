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
 probe pmpcfg0, 0x1, 0x1, 0, 3
 probe pmpaddr0, 0x12345, 0x12345, 0, 4
 probe pmpcfg0, 0x5, 0x5, 1, 9
 probe pmpaddr0, 0x12346, 0x12346, 1, 10
 probe pmpcfg0, 0x9, 0x9, 2, 15
 probe pmpaddr0, 0x12347, 0x12347, 2, 16
 probe pmpcfg0, 0xd, 0xd, 3, 21
 probe pmpaddr0, 0x12348, 0x12348, 3, 22
 li t0, 1
 j done
fail:
 li t0, 2
done:
 li t1, 0x3f0
 sw t0, 0(t1)
1: j 1b

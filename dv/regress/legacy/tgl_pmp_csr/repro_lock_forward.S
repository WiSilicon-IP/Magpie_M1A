// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text.init
.globl _start
_start:
 li t0, 0x80808080
 csrw pmpcfg0, t0
 nop
 nop
 nop
 nop
 csrw pmpcfg0, zero
 csrr s11, pmpcfg0
 nop
 nop
 nop
 nop
 csrr s10, pmpcfg0
 bne s10, t0, bad
 bne s11, t0, suspect
 li t0, 1
 j done
suspect:
 li t0, 2
 j done
bad:
 li t0, 3
done:
 li t1, 0x3f0
 sw t0, 0(t1)
1: j 1b

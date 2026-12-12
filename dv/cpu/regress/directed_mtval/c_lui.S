// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.section .text
.globl _start
_start:
  la t0, handler
  csrw mtvec, t0
fault:
  .2byte 0x6181
resume:
  j write_tohost
.align 2
handler:
  csrr t1, mtval
  csrr t2, mepc
  csrr t3, mcause
  la t0, resume
  csrw mepc, t0
  mret
.globl write_tohost
write_tohost:
  la t0, tohost
  li t1, 1
  sw t1, 0(t0)
1: j 1b
.section .data
.align 3
.globl tohost
tohost: .dword 0

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text.init
.globl _start
_start:
  la t0, handler
  csrw mtvec, t0
  la t0, fault_ret
  srli t0, t0, 2
  csrw pmpaddr0, t0
  li t0, 0x90
  csrw pmpcfg0, t0
  nop
  nop
  nop
  jal ra, function
fail:
  li t0, 2
  li t1, 0x3f0
  sw t0, 0(t1)
1: j 1b
handler:
  csrr t0, mcause
  li t1, 1
  bne t0, t1, fail
  csrr t0, mtval
  la t1, fault_ret
  bne t0, t1, fail
  csrr t0, mepc
  bne t0, t1, fail
  li t0, 1
  li t1, 0x3f0
  sw t0, 0(t1)
2: j 2b
.org 0x400
function:
  addi ra, zero, 0x70
fault_ret:
  ret

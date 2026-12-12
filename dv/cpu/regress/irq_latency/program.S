// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option rvc
.section .text
.global _start
_start:
  li s0, 0
  li s1, 0
  la t0, handler
  csrw mtvec, t0
  li t0, 8
  csrw mie, t0
  csrs mstatus, t0
loop:
  .option push
  .option norvc
  addi s1, s1, 1
  .option pop
  c.nop
  j loop
.org 0x100
handler:
  addi s0, s0, 1
  mret

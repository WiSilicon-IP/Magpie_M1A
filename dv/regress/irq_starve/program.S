// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text
.global _start
_start:
  la t0, handler
  csrw mtvec, t0
  li t0, 2048
  csrw mie, t0
  li t0, 8
  csrs mstatus, t0
  li s1, 3
  li s2, 7
loop:
#if LOOP == 0
  addi s1,s1,1
  j loop
#elif LOOP == 1
  call subroutine
  j loop
subroutine:
  addi s1,s1,1
  ret
#elif LOOP == 2
  lw s1,0(zero)
  j loop
#elif LOOP == 3
  mul s1,s1,s2
  divu s1,s1,s2
  j loop
#endif
.org 0x100
handler:
  addi s0,s0,1
  j handler

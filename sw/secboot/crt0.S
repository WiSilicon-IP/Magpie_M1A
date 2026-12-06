/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * crt0.S -- secure-boot ROM start-up: define every GPR, trap vector to
 * sb_trap, clear the ROM's SRAM work area with full-word writes (valid ECC
 * codewords on MEM_ECC SoCs), stack at its top, then main(). */
    .section .text.start, "ax"
    .globl _start
_start:
    csrw    mie, zero
    csrci   mstatus, 8
    .irp r, ra,gp,tp,t0,t1,t2,s0,s1,a0,a1,a2,a3,a4,a5,a6,a7,s2,s3,s4,s5,s6,s7,s8,s9,s10,s11,t3,t4,t5,t6
    mv      \r, zero
    .endr
.option push
.option norelax
    la      gp, __global_pointer$
.option pop
    la      t0, trap_entry
    csrw    mtvec, t0
    la      t0, __work_start
    la      t1, __work_end
1:  sw      zero, 0(t0)
    addi    t0, t0, 4
    bltu    t0, t1, 1b
    la      sp, __work_end
    call    main
2:  j       2b

    .balign 4
trap_entry:
    la      sp, __work_end
    call    sb_trap
3:  j       3b

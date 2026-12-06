/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * bus_err, RV32A part (HSR-CPU-05): errors on the beats of LR / SC / AMO.
 * tb.v: data 0x300..0x30f errors on read and write, 0x310..0x31f on write only. */
    .option norvc
    .text
    .globl _start
_start:
    la    x1, handler
    csrw  mtvec, x1
    li    x2, 0x300
    li    x8, 0x310
    li    x3, 0x7f
    li    x4, 0
    li    x20, 5
    li    x22, 0x55
    /* 1: LR, load beat errors -> load access fault */
    la    x9, r1
a1: lr.w  x3, (x2)
    addi  x4, x4, 1
r1: mv    x11, x5
    mv    x12, x6
    mv    x13, x7
    /* 2: AMO, load beat errors -> store/AMO access fault, no store beat */
    la    x9, r2
a2: amoadd.w x3, x20, (x2)
    addi  x4, x4, 1
r2: mv    x14, x5
    mv    x15, x7
    /* 3: AMO, store beat errors */
    la    x9, r3
a3: amoadd.w x3, x20, (x8)
    addi  x4, x4, 1
r3: mv    x16, x5
    mv    x17, x7
    /* 4: LR succeeds, SC store beat errors */
    la    x9, r4
    lr.w  x21, (x8)
a4: sc.w  x22, x20, (x8)
    addi  x4, x4, 1
r4: mv    x18, x5
    mv    x19, x6
    /* 5: a good AMO afterwards */
    li    x24, 0x100
    amoadd.w x23, x20, (x24)
    lw    x25, 0(x24)
done:
    j     done

    .balign 4
handler:
    csrr  x5, mcause
    csrr  x6, mepc
    csrr  x7, mtval
    addi  x10, x10, 1
    csrw  mepc, x9
    mret

    .org 0x100
    .word 0x600dbeef
    .word 0

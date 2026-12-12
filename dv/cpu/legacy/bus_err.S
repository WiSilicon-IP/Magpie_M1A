/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * bus_err directed program (HSR-CPU-05). Memory map of tb.v: fetch error at 0x200 and at
 * 0x284 (second word of a cross-boundary instruction), data error at 0x300..0x30f.
 * Results are left in registers; tb.v checks them when the hart reaches `done`. */
    .option norvc
    .text
    .globl _start
_start:
    la    x1, handler
    csrw  mtvec, x1
    li    x2, 0x300
    li    x3, 0x7f
    li    x4, 0
    /* 1: load from an erroring address */
    la    x9, r1
ld1:lw    x3, 0(x2)
    addi  x4, x4, 1          /* must be skipped */
r1: mv    x11, x5
    mv    x12, x6
    mv    x13, x7
    /* 2: store to an erroring address */
    la    x9, r2
st1:sw    x1, 4(x2)
    sw    x1, 0x108(x0)      /* younger store must never reach OBI on the error path */
    addi  x4, x4, 1
r2: mv    x14, x5
    mv    x15, x6
    mv    x16, x7
    /* 3: fetch from an erroring address */
    la    x9, r3
    li    x8, 0x200
    jr    x8
    addi  x4, x4, 1
r3: mv    x17, x5
    mv    x18, x6
    mv    x19, x7
    /* 4: byte load and halfword store errors, back to back with good accesses */
    la    x9, r4
    lw    x20, 0x100(x0)     /* good load just before */
ld2:lbu   x21, 9(x2)
    addi  x4, x4, 1
r4: mv    x22, x5
    mv    x23, x7
    la    x9, r5
st2:sh    x1, 12(x2)
    addi  x4, x4, 1
r5: mv    x24, x5
    sw    x20, 0x104(x0)     /* good store right after */
    lw    x25, 0x104(x0)
    /* 5: cross-boundary 32-bit instruction whose second word errors (0x282/0x284) */
    la    x9, r6
    li    x8, 0x280
    jr    x8
r6: mv    x26, x5
    mv    x27, x6
    mv    x28, x7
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

    .org 0x200
    addi  x4, x4, 1          /* never executed: the fetch errors */
    j     done

    .org 0x280
    .option rvc
    c.nop                    /* 0x280 */
    .option norvc
    addi  x4, x4, 1          /* 0x282..0x285: second half lies in the erroring word 0x284 */
    j     done

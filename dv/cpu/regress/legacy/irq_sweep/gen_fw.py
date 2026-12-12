#!/usr/bin/python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Generate one firmware.S per instruction class for the interrupt sweep.
Each program: setup (mtvec, mie=MSIE|MTIE|MEIE, mstatus.MIE), register init, `blk_start:` <class block> `blk_end:`,
16 nops, store 1 to tohost. The handler only touches the scratch page 0xFFFFF000 (x0-relative) and t0/t1 (saved there),
so an interrupt is architecturally transparent; synchronous ecalls (mret class) advance mepc by 4."""
import sys
from pathlib import Path

INIT = [f'li {r}, {v}' for r, v in [('s2', 0x13579bdf), ('s3', -7), ('s4', 0x7fffffff), ('s5', 12), ('s6', 0x0f0f0f0f),
        ('s7', 3), ('s8', 0x80000000), ('s9', 0x55aa33cc), ('a2', 100), ('a3', -3)]] + ['la s10, data', 'la s11, data+64']

BLOCKS = {
 'slow_b2b': """li s1, 4
1:  lw a0, 0(s10)
    lw a1, 4(s10)
    lw a4, 8(s10)
    lw a5, 12(s10)
    addi s1, s1, -1
    bnez s1, 1b""",
 'slow_use': """li s1, 4
1:  lw a0, 0(s10)
    addi a1, a0, 1
    lw a4, 4(s10)
    xor a5, a4, a1
    addi s1, s1, -1
    bnez s1, 1b""",
 'slow_branch': """li s1, 4
1:  lw a0, 0(s10)
    addi s1, s1, -1
    bnez s1, 1b""",

 'alu': """add a0, s2, s3
    sub a1, s4, s5
    xor a4, a0, s6
    sll a5, s6, s7
    sra a6, s8, s7
    slt a7, s3, s5
    sltu t2, s3, s5
    lui t3, 0x12345
    auipc t4, 0x10
    addi t5, a0, -2047
    or t6, a1, a4
    andi s1, t6, 0x5a5""",
 'load': """lw a0, 0(s10)
    lh a1, 4(s10)
    lhu a4, 6(s10)
    lb a5, 9(s10)
    lbu a6, 11(s10)
    lw a7, 12(s10)
    add t2, a7, a0
    lw t3, 16(s10)
    addi t4, t3, 1
    lw t5, 20(s10)
    lw t6, 24(s10)
    xor s1, t5, t6""",
 'store': """sw s2, 0(s11)
    sh s3, 4(s11)
    sb s4, 7(s11)
    sw s6, 8(s11)
    sb s9, 12(s11)
    sh s8, 14(s11)
    sw s5, 16(s11)
    sw s7, 20(s11)
    lw a0, 0(s11)
    sw a0, 24(s11)
    sh a0, 28(s11)
    sw s9, 32(s11)""",
 'sc_amo': """lr.w a0, (s11)
    sc.w a1, s2, (s11)
    amoadd.w a4, s3, (s11)
    lw a5, 0(s11)""",
 'amo_amo': """amoadd.w a4, s3, (s11)
    amoswap.w a5, s6, (s11)
    lw a6, 0(s11)""",
 # AMOs separated by one instruction: back-to-back AMOs hit a separate RTL issue (see README, sc_amo/amo_amo)
 'amo': """amoswap.w a0, s9, (s11)
    addi a1, a0, 1
    amoadd.w a4, s3, (s11)
    nop
    amoswap.w a5, s6, (s11)
    nop
    amoor.w a6, s9, (s11)
    nop
    amoxor.w a7, s5, (s11)
    nop
    amomax.w t5, s3, (s11)
    nop
    amominu.w t6, s7, (s11)
    lw s1, 0(s11)""",
 'lrsc': """lr.w t2, (s11)
    addi t3, t2, 5
    sc.w t4, t3, (s11)
    lw a0, 0(s11)
    lr.w a1, (s11)
    nop
    nop
    sc.w a4, s9, (s11)
    lw a5, 0(s11)
    add a6, a5, t4""",
 'lrsc_b2b': """lr.w a0, (s11)
    sc.w a1, s2, (s11)
    lw a4, 0(s11)""",
 'lrsc_gap': """lr.w a0, (s11)
    nop
    nop
    nop
    sc.w a1, s2, (s11)
    lw a4, 0(s11)""",
 'lrsc_dep': """lr.w a0, (s11)
    addi a5, a0, 1
    sc.w a1, a5, (s11)
    lw a4, 0(s11)""",
 'csr_read': """csrr a0, mscratch
    csrr a1, mtvec
    csrr a4, mie
    csrr a5, misa
    csrr a6, mhartid
    add a7, a0, a1
    csrr t2, mscratch
    csrr t3, mtvec
    csrr t4, misa
    xor t5, t2, t3
    csrr t6, mie
    or s1, t5, t6""",
 'csr_write': """csrw mscratch, s2
    csrr a0, mscratch
    csrs mscratch, s6
    csrc mscratch, s9
    csrrw a1, mscratch, s4
    csrrs a4, mscratch, s5
    csrrc a5, mscratch, s7
    csrwi mscratch, 21
    csrrsi a6, mscratch, 10
    csrrci a7, mscratch, 3
    csrw mie, t0
    csrr t2, mscratch""",
 'mret': """addi a0, s2, 1
    ecall
    addi a1, a0, 2
    ecall
    addi a4, a1, 3
    ecall
    addi a5, a4, 4
    add a6, a5, a0""",
 'br_taken': """beq s5, s5, 1f
    addi a0, a0, 1
1:  bne s2, s3, 2f
    addi a0, a0, 2
2:  blt s3, s5, 3f
    addi a0, a0, 4
3:  bltu s5, s3, 4f
    addi a0, a0, 8
4:  bge s5, s3, 5f
    addi a0, a0, 16
5:  addi a1, s2, 9
    bgeu s3, s5, 6f
    addi a1, a1, 1
6:  addi a4, a1, 1""",
 'br_not': """bne s5, s5, 9f
    addi a0, s2, 1
    beq s2, s3, 9f
    addi a1, a0, 1
    bge s3, s5, 9f
    addi a4, a1, 1
    bltu s3, s5, 9f
    addi a5, a4, 1
    blt s5, s3, 9f
    addi a6, a5, 1
    bgeu s5, s3, 9f
    addi a7, a6, 1
    j 8f
9:  addi a7, a7, 99
8:  nop""",
 'jal': """jal ra, 1f
    addi a1, a0, 7
    j 3f
1:  addi a0, s2, 5
    jal x0, 2f
    addi a0, a0, 100
2:  ret
3:  jal t2, 4f
    addi a4, a1, 1
4:  addi a5, a1, 2
    jal ra, 5f
    j 6f
5:  addi a6, a5, 3
    ret
6:  addi a7, a6, 4""",
 'jalr': """la t3, 1f
    jalr t4, 0(t3)
    addi a0, a0, 100
1:  addi a0, s2, 1
    la t5, 2f
    jalr ra, 4(t5)
    j 3f
2:  addi a1, a0, 100
    addi a1, a0, 2
    ret
3:  la t6, 4f
    jalr x0, t6
    addi a4, a4, 100
4:  addi a4, a1, 3""",
 'mul': """mul a0, s2, s3
    mulh a1, s2, s3
    mulhu a4, s2, s3
    mulhsu a5, s3, s2
    mul a6, a0, a1
    add a7, a6, a4
    mul t2, s4, s4
    mulh t3, s8, s8
    mulhu t4, s9, s6
    add t5, t2, t3
    mul t6, t5, s7
    xor s1, t6, t4""",
 'div': """div a0, s2, s7
    divu a1, s2, s7
    rem a4, s3, s7
    remu a5, s3, s7
    add a6, a0, a4
    div a7, s8, s3
    div t2, s4, zero
    remu t3, s9, s5
    divu t4, s6, s5
    add t5, t2, t3
    rem t6, s8, s3
    xor s1, t6, t5""",
 'rvc': """.option rvc
    mv s1, s10
    c.li a0, 13
    c.addi a0, 5
    c.mv a1, a0
    c.add a1, s2
    c.lw a4, 0(s1)
    c.sw a1, 64(s1)
    c.slli a4, 3
    c.beqz a0, 1f
    c.addi a0, -1
1:  c.bnez a0, 2f
    c.li a5, 1
2:  c.j 3f
    c.li a5, 2
3:  c.and a1, a0
    c.nop
.option norvc""",
 'xboundary': """.option rvc
    c.nop
    addi a0, s2, 3
    lw a1, 0(s10)
    c.addi a0, 1
    beq a0, a0, 1f
    c.addi a0, 7
1:  sw a0, 8(s11)
    c.mv a4, a0
    mul a5, a4, s7
    c.nop
    jal ra, 2f
    j 3f
2:  addi a6, a5, 1
    ret
3:  add a7, a6, a1
.option norvc""",
}

# Default sweep set. Probe/repro classes (lrsc_b2b, lrsc_gap, lrsc_dep, sc_amo, amo_amo) run only when named.
DEFAULT_CLASSES = ['alu', 'load', 'store', 'amo', 'lrsc', 'csr_read', 'csr_write', 'mret', 'br_taken', 'br_not',
                   'jal', 'jalr', 'mul', 'div', 'rvc', 'xboundary']

def program(cls):
    body = BLOCKS[cls]
    return f""".option norvc
.section .text
.globl _start
_start:
    la t0, handler
    csrw mtvec, t0
    li t0, 0x888
    csrw mie, t0
    li s0, 0x12121212
    csrw mscratch, s0
    {chr(10).join('    ' + i for i in INIT).strip()}
    li t0, 0x888
    csrsi mstatus, 8
    nop
    nop
.globl blk_start
blk_start:
    {body}
.globl blk_end
blk_end:
    nop
{chr(10).join(['    nop'] * 16)}
    la t0, tohost
    li t1, 1
1:  sw t1, 0(t0)
    j 1b

.balign 64
.option norvc
.globl handler
handler:
    sw t0, -16(x0)
    sw t1, -12(x0)
    csrr t0, mcause
    bltz t0, 1f
    csrr t0, mepc
    addi t0, t0, 4
    csrw mepc, t0
    j 2f
1:  li t1, 0x888
    sw t1, -32(x0)
    lw t1, -8(x0)
    addi t1, t1, 1
    sw t1, -8(x0)
2:  lw t0, -16(x0)
    lw t1, -12(x0)
    mret

.section .data
.balign 64
.globl data
data:
    .word 0x8badf00d, 0x9234fedc, 0x00ff80ff, 0x11223344, 0xfffffff0, 0x00000007, 0x01010101, 0x7f7f7f7f
    .fill 32, 4, 0
.balign 64
.globl tohost
tohost: .word 0
.globl fromhost
fromhost: .word 0
"""

if __name__ == '__main__':
    out = Path(sys.argv[2])
    out.write_text(program(sys.argv[1]))

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
.option norvc
.section .text.init
.globl _start
_start:
lui t0, 1; auipc t1, 1
lui t0, 2; auipc t1, 2
lui t0, 4; auipc t1, 4
lui t0, 8; auipc t1, 8
lui t0, 16; auipc t1, 16
lui t0, 32; auipc t1, 32
lui t0, 64; auipc t1, 64
lui t0, 128; auipc t1, 128
lui t0, 256; auipc t1, 256
lui t0, 512; auipc t1, 512
lui t0, 1024; auipc t1, 1024
lui t0, 2048; auipc t1, 2048
lui t0, 4096; auipc t1, 4096
lui t0, 8192; auipc t1, 8192
lui t0, 16384; auipc t1, 16384
lui t0, 32768; auipc t1, 32768
lui t0, 65536; auipc t1, 65536
lui t0, 131072; auipc t1, 131072
lui t0, 262144; auipc t1, 262144
lui t0, 524288; auipc t1, 524288
csrrwi t0, mscratch, 0; csrrsi t1, mscratch, 0; csrrci t2, mscratch, 0
csrrwi t0, mscratch, 1; csrrsi t1, mscratch, 1; csrrci t2, mscratch, 1
csrrwi t0, mscratch, 2; csrrsi t1, mscratch, 2; csrrci t2, mscratch, 2
csrrwi t0, mscratch, 3; csrrsi t1, mscratch, 3; csrrci t2, mscratch, 3
csrrwi t0, mscratch, 4; csrrsi t1, mscratch, 4; csrrci t2, mscratch, 4
csrrwi t0, mscratch, 5; csrrsi t1, mscratch, 5; csrrci t2, mscratch, 5
csrrwi t0, mscratch, 6; csrrsi t1, mscratch, 6; csrrci t2, mscratch, 6
csrrwi t0, mscratch, 7; csrrsi t1, mscratch, 7; csrrci t2, mscratch, 7
csrrwi t0, mscratch, 8; csrrsi t1, mscratch, 8; csrrci t2, mscratch, 8
csrrwi t0, mscratch, 9; csrrsi t1, mscratch, 9; csrrci t2, mscratch, 9
csrrwi t0, mscratch, 10; csrrsi t1, mscratch, 10; csrrci t2, mscratch, 10
csrrwi t0, mscratch, 11; csrrsi t1, mscratch, 11; csrrci t2, mscratch, 11
csrrwi t0, mscratch, 12; csrrsi t1, mscratch, 12; csrrci t2, mscratch, 12
csrrwi t0, mscratch, 13; csrrsi t1, mscratch, 13; csrrci t2, mscratch, 13
csrrwi t0, mscratch, 14; csrrsi t1, mscratch, 14; csrrci t2, mscratch, 14
csrrwi t0, mscratch, 15; csrrsi t1, mscratch, 15; csrrci t2, mscratch, 15
csrrwi t0, mscratch, 16; csrrsi t1, mscratch, 16; csrrci t2, mscratch, 16
csrrwi t0, mscratch, 17; csrrsi t1, mscratch, 17; csrrci t2, mscratch, 17
csrrwi t0, mscratch, 18; csrrsi t1, mscratch, 18; csrrci t2, mscratch, 18
csrrwi t0, mscratch, 19; csrrsi t1, mscratch, 19; csrrci t2, mscratch, 19
csrrwi t0, mscratch, 20; csrrsi t1, mscratch, 20; csrrci t2, mscratch, 20
csrrwi t0, mscratch, 21; csrrsi t1, mscratch, 21; csrrci t2, mscratch, 21
csrrwi t0, mscratch, 22; csrrsi t1, mscratch, 22; csrrci t2, mscratch, 22
csrrwi t0, mscratch, 23; csrrsi t1, mscratch, 23; csrrci t2, mscratch, 23
csrrwi t0, mscratch, 24; csrrsi t1, mscratch, 24; csrrci t2, mscratch, 24
csrrwi t0, mscratch, 25; csrrsi t1, mscratch, 25; csrrci t2, mscratch, 25
csrrwi t0, mscratch, 26; csrrsi t1, mscratch, 26; csrrci t2, mscratch, 26
csrrwi t0, mscratch, 27; csrrsi t1, mscratch, 27; csrrci t2, mscratch, 27
csrrwi t0, mscratch, 28; csrrsi t1, mscratch, 28; csrrci t2, mscratch, 28
csrrwi t0, mscratch, 29; csrrsi t1, mscratch, 29; csrrci t2, mscratch, 29
csrrwi t0, mscratch, 30; csrrsi t1, mscratch, 30; csrrci t2, mscratch, 30
csrrwi t0, mscratch, 31; csrrsi t1, mscratch, 31; csrrci t2, mscratch, 31
li sp, 0x3000
li s0, 0x2000
.option rvc
c.sw x8, 0(s0); c.lw x8, 0(s0)
c.sw x9, 0(s0); c.lw x9, 0(s0)
c.sw x10, 0(s0); c.lw x10, 0(s0)
c.sw x11, 0(s0); c.lw x11, 0(s0)
c.sw x12, 0(s0); c.lw x12, 0(s0)
c.sw x13, 0(s0); c.lw x13, 0(s0)
c.sw x14, 0(s0); c.lw x14, 0(s0)
c.sw x15, 0(s0); c.lw x15, 0(s0)
c.sw x8, 4(s0); c.lw x8, 4(s0)
c.sw x9, 4(s0); c.lw x9, 4(s0)
c.sw x10, 4(s0); c.lw x10, 4(s0)
c.sw x11, 4(s0); c.lw x11, 4(s0)
c.sw x12, 4(s0); c.lw x12, 4(s0)
c.sw x13, 4(s0); c.lw x13, 4(s0)
c.sw x14, 4(s0); c.lw x14, 4(s0)
c.sw x15, 4(s0); c.lw x15, 4(s0)
c.sw x8, 8(s0); c.lw x8, 8(s0)
c.sw x9, 8(s0); c.lw x9, 8(s0)
c.sw x10, 8(s0); c.lw x10, 8(s0)
c.sw x11, 8(s0); c.lw x11, 8(s0)
c.sw x12, 8(s0); c.lw x12, 8(s0)
c.sw x13, 8(s0); c.lw x13, 8(s0)
c.sw x14, 8(s0); c.lw x14, 8(s0)
c.sw x15, 8(s0); c.lw x15, 8(s0)
c.sw x8, 16(s0); c.lw x8, 16(s0)
c.sw x9, 16(s0); c.lw x9, 16(s0)
c.sw x10, 16(s0); c.lw x10, 16(s0)
c.sw x11, 16(s0); c.lw x11, 16(s0)
c.sw x12, 16(s0); c.lw x12, 16(s0)
c.sw x13, 16(s0); c.lw x13, 16(s0)
c.sw x14, 16(s0); c.lw x14, 16(s0)
c.sw x15, 16(s0); c.lw x15, 16(s0)
c.sw x8, 32(s0); c.lw x8, 32(s0)
c.sw x9, 32(s0); c.lw x9, 32(s0)
c.sw x10, 32(s0); c.lw x10, 32(s0)
c.sw x11, 32(s0); c.lw x11, 32(s0)
c.sw x12, 32(s0); c.lw x12, 32(s0)
c.sw x13, 32(s0); c.lw x13, 32(s0)
c.sw x14, 32(s0); c.lw x14, 32(s0)
c.sw x15, 32(s0); c.lw x15, 32(s0)
c.sw x8, 64(s0); c.lw x8, 64(s0)
c.sw x9, 64(s0); c.lw x9, 64(s0)
c.sw x10, 64(s0); c.lw x10, 64(s0)
c.sw x11, 64(s0); c.lw x11, 64(s0)
c.sw x12, 64(s0); c.lw x12, 64(s0)
c.sw x13, 64(s0); c.lw x13, 64(s0)
c.sw x14, 64(s0); c.lw x14, 64(s0)
c.sw x15, 64(s0); c.lw x15, 64(s0)
c.sw x8, 124(s0); c.lw x8, 124(s0)
c.sw x9, 124(s0); c.lw x9, 124(s0)
c.sw x10, 124(s0); c.lw x10, 124(s0)
c.sw x11, 124(s0); c.lw x11, 124(s0)
c.sw x12, 124(s0); c.lw x12, 124(s0)
c.sw x13, 124(s0); c.lw x13, 124(s0)
c.sw x14, 124(s0); c.lw x14, 124(s0)
c.sw x15, 124(s0); c.lw x15, 124(s0)
c.swsp s0, 0(sp); c.lwsp s1, 0(sp)
c.swsp s0, 4(sp); c.lwsp s1, 4(sp)
c.swsp s0, 8(sp); c.lwsp s1, 8(sp)
c.swsp s0, 16(sp); c.lwsp s1, 16(sp)
c.swsp s0, 32(sp); c.lwsp s1, 32(sp)
c.swsp s0, 64(sp); c.lwsp s1, 64(sp)
c.swsp s0, 128(sp); c.lwsp s1, 128(sp)
c.swsp s0, 252(sp); c.lwsp s1, 252(sp)
c.addi4spn s1, sp, 4
c.addi4spn s1, sp, 8
c.addi4spn s1, sp, 16
c.addi4spn s1, sp, 32
c.addi4spn s1, sp, 64
c.addi4spn s1, sp, 128
c.addi4spn s1, sp, 256
c.addi4spn s1, sp, 512
c.addi4spn s1, sp, 1020
c.addi16sp sp, 16
c.addi16sp sp, -16
c.addi16sp sp, 32
c.addi16sp sp, -32
c.addi16sp sp, 64
c.addi16sp sp, -64
c.addi16sp sp, 128
c.addi16sp sp, -128
c.addi16sp sp, 256
c.addi16sp sp, -256
c.addi16sp sp, -512
c.addi16sp sp, 496
c.addi16sp sp, 16
.option rvc
li s1, 1
c.beqz s1, .+2
c.beqz s1, .+4
c.beqz s1, .+8
c.beqz s1, .+16
c.beqz s1, .+32
c.beqz s1, .+64
c.beqz s1, .+128
c.beqz s1, .+256
c.beqz s1, .-256
c.j .+2
.space 0
c.j .+4
.space 2
c.j .+8
.space 6
c.j .+16
.space 14
c.j .+32
.space 30
c.j .+64
.space 62
c.j .+128
.space 126
c.j .+256
.space 254
c.j .+512
.space 510
c.j .+1024
.space 1022
j 2f
1: j 3f
2: c.j 1b
3:
.option norvc
jal zero, .+4
.space 0
jal zero, .+8
.space 4
jal zero, .+16
.space 12
jal zero, .+32
.space 28
jal zero, .+64
.space 60
jal zero, .+128
.space 124
jal zero, .+256
.space 252
jal zero, .+512
.space 508
jal zero, .+1024
.space 1020
jal zero, .+2048
.space 2044
j 5f
4: j 6f
5: jal zero, 4b
6:
.insn b 0x63, 1, zero, zero, .+2
.insn b 0x63, 1, zero, zero, .+4
.insn b 0x63, 1, zero, zero, .+8
.insn b 0x63, 1, zero, zero, .+16
.insn b 0x63, 1, zero, zero, .+32
.insn b 0x63, 1, zero, zero, .+64
.insn b 0x63, 1, zero, zero, .+128
.insn b 0x63, 1, zero, zero, .+256
.insn b 0x63, 1, zero, zero, .+512
.insn b 0x63, 1, zero, zero, .+1024
.insn b 0x63, 1, zero, zero, .+2048
.insn b 0x63, 1, zero, zero, .-4096
j pass

pass: ebreak
fail: li t0, 2; li t1, 0x3f0; sw t0, 0(t1)
1: j 1b

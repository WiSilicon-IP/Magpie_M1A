// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// One instruction of every class next to each other, self-checking (lane/fault).
// run.sh sweeps it: every PC is predicted taken once (BP_CHAOS_MODE=5) with two target
// offsets, so every class sits in MEM with its own prediction recovery armed, and the
// instruction before / after each trap, mret, fence.i and AMO is mispredicted too.
// Traps taken on purpose: misaligned load (4), PMP load fault (5), PMP store fault (7),
// ecall (11); the handler skips the instruction and counts.
// SWEEP
    .option norvc
    .section .init
    .globl _start
_start:
    la   t0, handler
    csrw mtvec, t0
    li   s9, 0                  // trap count
    li   s10, 0                 // cause signature
    // PMP entry 0: NAPOT 8 bytes at pmp_hole, locked, no R/W/X (applies to M-mode)
    la   t0, pmp_hole
    srli t0, t0, 2
    csrw pmpaddr0, t0
    li   t0, 0x98               // L=1, A=NAPOT(3)<<3 -> 0x18|0x80 ; NA4 would be 0x10
    csrw pmpcfg0, t0
    la   s0, data
    // ---- ALU / M
    li   a1, 1234
    li   a2, -77
    add  a3, a1, a2             // 1157
    mul  a4, a1, a2             // -95018
    div  a5, a4, a2             // 1234
    rem  a6, a1, a2             // 1234 % -77 = 2
    // ---- loads / stores
    sw   a3, 0(s0)
    lw   t1, 0(s0)
    sh   a2, 4(s0)
    lh   t2, 4(s0)              // -77
    sb   a1, 6(s0)
    lbu  t3, 6(s0)              // 1234 & 0xff = 0xd2
    lw   t4, 1(s0)              // misaligned -> trap 4, skipped (t4 stays 0)
    la   t5, pmp_hole
    lw   t6, 0(t5)              // PMP -> trap 5, skipped
    sw   a1, 4(t5)              // PMP -> trap 7, skipped
    // ---- CSR
    li   t0, 0x5a5a
    csrrw t0, mscratch, t0      // t0 <- old (0)
    csrrs a7, mscratch, zero    // a7 <- 0x5a5a
    // ---- atomics
    li   t0, 10
    sw   t0, 8(s0)
    addi s1, s0, 8
    li   t0, 5
    amoadd.w s2, t0, (s1)       // s2 = 10, mem = 15
    li   t0, 99
    amoswap.w s3, t0, (s1)      // s3 = 15, mem = 99
    lr.w s4, (s1)               // 99
    li   t0, 7
    sc.w s5, t0, (s1)           // expect success (0) unless reservation is lost
    lw   s6, 8(s0)
    // ---- fences, call/return, ecall
    fence
    fence.i
    jal  ra, func               // s7 = 42
    ecall                       // trap 11, skipped
    nop
    // ---- checks
    li   t0, 1157;  bne a3, t0, f1
    li   t0, -95018; bne a4, t0, f2
    li   t0, 1234;  bne a5, t0, f3
    li   t0, 2;     bne a6, t0, f4
    bne  t1, a3, f5
    li   t0, -77;   bne t2, t0, f6
    li   t0, 0xd2;  bne t3, t0, f7
    bnez t4, f8
    bnez t6, f9
    li   t0, 0x5a5a; bne a7, t0, f10
    li   t0, 10;    bne s2, t0, f11
    li   t0, 15;    bne s3, t0, f12
    li   t0, 99;    bne s4, t0, f13
    // SC may fail only spuriously; then memory must still be 99
    beqz s5, 1f
    li   t0, 99;    bne s6, t0, f14
    j    2f
1:  li   t0, 7;     bne s6, t0, f15
2:  li   t0, 42;    bne s7, t0, f16
    li   t0, 4;     bne s9, t0, f17
    li   t0, (4 + 5 + 7 + 11); bne s10, t0, f18
    li   t0, 1
    j    report
func:
    li   s7, 42
    ret
handler:
    csrr t0, mcause
    add  s10, s10, t0
    addi s9, s9, 1
    csrr t0, mepc
    addi t0, t0, 4
    csrw mepc, t0
    mret
f1: li t0, 0x101; j report
f2: li t0, 0x102; j report
f3: li t0, 0x103; j report
f4: li t0, 0x104; j report
f5: li t0, 0x105; j report
f6: li t0, 0x106; j report
f7: li t0, 0x107; j report
f8: li t0, 0x108; j report
f9: li t0, 0x109; j report
f10: li t0, 0x10a; j report
f11: li t0, 0x10b; j report
f12: li t0, 0x10c; j report
f13: li t0, 0x10d; j report
f14: li t0, 0x10e; j report
f15: li t0, 0x10f; j report
f16: li t0, 0x110; j report
f17: li t0, 0x111; j report
f18: li t0, 0x112; j report
report:
    li   t1, 0x3f0
    sw   t0, 0(t1)
3:  j    3b
    .balign 16
data:
    .word 0, 0, 0, 0
    .balign 8
pmp_hole:
    .word 0x11111111, 0x22222222

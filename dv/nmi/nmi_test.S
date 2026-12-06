// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// m1a3 NMI directed program (tb_m1a3_nmi.sv pulses nmi_i and checks the trap reports).
// Interrupts stay disabled (mstatus.MIE = 0): only the NMI may enter the handler.
    .option norvc
    .section .text
    .globl _start
_start:
    la   t0, handler
    csrw mtvec, t0
    csrr s0, mimpid          // checked by the bench (commit write-back)
    li   s1, 0               // NMI count
    li   s2, 0               // loop counter
loop:
    addi s2, s2, 1
    li   t1, 3
    blt  s1, t1, loop        // three NMIs: two while running, one wakes WFI
    j    done
wfi_phase:
    wfi
    j    loop

    .balign 16
handler:                     // count, report, return; long body so a 2nd NMI arrives inside it
    addi s1, s1, 1
    csrr t2, mcause
    csrr t3, mepc
    li   t4, 40
1:  addi t4, t4, -1
    bnez t4, 1b
    li   t1, 2
    bne  s1, t1, 2f
    la   t3, wfi_phase       // after the 2nd NMI continue at the WFI
    csrw mepc, t3
2:  mret

    .balign 16
done:
    ebreak

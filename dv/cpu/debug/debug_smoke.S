// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// m1a3 debug smoke program (tb_m1a3_debug.sv drives the debug interface and checks the results)
    .option norvc
    .section .text
    .globl _start
_start:
    la   t0, handler
    csrw mtvec, t0
    li   a0, 0
loop:                       // halt / step target: a0 counts iterations
    addi a0, a0, 1
    j    loop

    .balign 16
brk:                        // dpc = brk with dcsr.ebreakm: ebreak enters debug (cause 1, dpc = brk)
    ebreak
    j    brk

    .balign 16
ldtest:                     // load trigger on data: halts before the load (a1 unchanged)
    li   a1, 0x55
    la   t1, data
    lw   a1, 0(t1)
    j    ldtest

    .balign 16
wfiloop:                    // halt request while sleeping in WFI (interrupts disabled)
    wfi
    j    wfiloop

    .balign 16
handler:
    j    handler

    .balign 16
data:
    .word 0x12345678

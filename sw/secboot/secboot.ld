/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms.
 * secboot.ld -- secure-boot ROM: code and constants in ROM (32 KB), no
 * initialised data; .bss and stack in the first 8 KB of SRAM. */
OUTPUT_ARCH(riscv)
ENTRY(_start)
MEMORY
{
    ROM  (rx)  : ORIGIN = 0x00000000, LENGTH = 32K
    WORK (rw)  : ORIGIN = 0x20000000, LENGTH = 8K
}
SECTIONS
{
    .text : {
        KEEP(*(.text.start))
        *(.text .text.*)
        *(.rodata .rodata.* .srodata .srodata.*)
        . = ALIGN(4);
    } > ROM
    .bss (NOLOAD) : {
        __work_start = .;
        *(.sbss .sbss.* .bss .bss.* COMMON)
        . = ALIGN(4);
    } > WORK
    __global_pointer$ = __work_start + 0x800;
    __work_end = ORIGIN(WORK) + LENGTH(WORK);
    .data : { *(.data .data.* .sdata .sdata.*) } > WORK
    ASSERT(SIZEOF(.data) == 0, "secure-boot ROM must not have initialised data")
    /DISCARD/ : { *(.comment) *(.riscv.attributes) *(.note*) *(.eh_frame*) }
}

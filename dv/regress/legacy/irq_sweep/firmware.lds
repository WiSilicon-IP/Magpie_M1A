/* SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
 * Copyright (c) 2026 WiSilicon. All rights reserved.
 * Magpie_M1A — see LICENSE for terms. */
OUTPUT_ARCH(riscv)
ENTRY(_start)
SECTIONS
{
  . = 0x00001000;
  .text : { *(.text*) }
  . = ALIGN(64);
  .data : { *(.data*) *(.sdata*) *(.bss*) }
}

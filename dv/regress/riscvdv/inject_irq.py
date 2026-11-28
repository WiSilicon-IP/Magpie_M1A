# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Adapt the common firmware for the interrupt-transparent experiment."""
from pathlib import Path
import re


def inject_irq(path: Path):
    s = path.read_text()
    # Preserve the generated status bits and scratch register: the initial
    # mret copies MPIE into MIE, and each seed can choose a different register.
    init = re.search(r'(?ms)^init_machine_mode:\s*\n(.*?)(?=^init:)', s)
    if not init:
        raise ValueError('missing machine-mode initialization')
    block = init.group(1)
    def set_init_csr(text, csr, update):
        pattern = rf'(li\s+(x\d+),\s*)(0x[0-9a-fA-F]+)(\s*\n\s*csrw\s+0x{csr},\s*\2\b)'
        return re.subn(pattern, lambda m: m.group(1) + hex(update(int(m.group(3), 16))) + m.group(4), text, count=1)
    block, a = set_init_csr(block, '300', lambda value: value | 0x80)
    block, b = set_init_csr(block, '304', lambda value: value | 0x888)
    s = s[:init.start(1)] + block + s[init.end(1):]
    # These synchronous sweep reads are dead: x6 is overwritten immediately.
    # Trap state may legitimately differ after an interrupt, so replace only
    # this exact probe with fixed-width writes, preserving program addresses.
    overwrite = "                  csrr x6, 0xc00\n"
    probe = ''.join(f"                  csrr x6, 0x{csr:03x}\n" for csr in (0x341, 0x342, 0x343, 0x344)) + overwrite
    replacement = ''.join(f"                  .4byte 0x00000313 # IRQ: omit {csr:03x} dead read\n" for csr in (0x341, 0x342, 0x343, 0x344)) + overwrite
    if s.count(probe) != 1:
        raise ValueError('expected exactly one contiguous trap-CSR sweep')
    s = s.replace(probe, replacement, 1)
    # mcause holds the interrupted x31 temporarily. Its interrupted value is
    # already replaced by the architectural trap entry; the handler reconstructs
    # the cause after preserving x30/x31 in the TB-only scratch window.
    # Select cause using only x31 and immediate arithmetic; restore original
    # cause before using x30. The original x31 stays in mcause until saved.
    dispatch = '''mtvec_handler:
                  csrrw x31, mcause, x31
                  bgez x31, irq_sync
                  slli x31, x31, 28
                  srli x31, x31, 28
                  addi x31, x31, -3
                  beqz x31, irq_software
                  addi x31, x31, -4
                  beqz x31, irq_timer
                  j irq_external
irq_sync:
                  csrrw x31, mcause, x31
                  j j18_resume_trap_handler
irq_software:
                  lui x31, 0x50000
                  sw x30, 16(x31)
                  csrr x30, mcause
                  sw x30, 20(x31)
                  li x30, 0x80000003
                  csrw mcause, x30
                  li x30, 8
                  j irq_ack
irq_timer:
                  lui x31, 0x50000
                  sw x30, 16(x31)
                  csrr x30, mcause
                  sw x30, 20(x31)
                  li x30, 0x80000007
                  csrw mcause, x30
                  li x30, 0x80
                  j irq_ack
irq_external:
                  lui x31, 0x50000
                  sw x30, 16(x31)
                  csrr x30, mcause
                  sw x30, 20(x31)
                  li x30, 0x8000000b
                  csrw mcause, x30
                  li x30, 0x800
irq_ack:
                  sw x30, 0(x31)
                  lw x30, 16(x31)
                  lw x31, 20(x31)
                  mret
'''
    s, c = re.subn(r'mtvec_handler:\s*\n\s*j j18_resume_trap_handler\s*\n', dispatch, s, count=1)
    if (a,b,c) != (1,1,1):
        raise ValueError(f'firmware does not have expected initialization/handler: {a,b,c}')
    path.write_text(s)

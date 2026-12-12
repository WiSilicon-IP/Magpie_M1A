#!/usr/bin/python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Deterministic mixed streams on the interrupt-sweep Spike/reference oracle."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(os.environ['MAGPIE_ROOT']) / 'dv/cpu/regress/legacy/irq_sweep'))
import gen_fw
import sweep
import throttle

# The reused sweep defaults to 45/64; enforce the stated 70% ceiling.
throttle.FRAC = min(throttle.FRAC, 0.70)

for seed in (20, 21, 22):
    rng = random.Random(seed)
    lines = ['li s1, 3', '1:']
    for i in range(12):
        offset = 4 * rng.randrange(8)
        n = rng.randrange(4)
        lines += [f'lw a0, {offset}(s10)']
        if n == 0:
            lines += ['addi a1, a0, 1', f'beq a1, zero, .Lskip_{seed}_{i}', 'xor a4, a1, s2', f'.Lskip_{seed}_{i}:']
        elif n == 1:
            lines += ['divu a1, a0, s7', 'add a4, a1, s3']
        elif n == 2:
            lines += ['csrrw a1, mscratch, a0', 'csrr a4, mscratch']
        else:
            lines += [f'jal ra, .Lfn_{seed}_{i}', f'j .Lend_{seed}_{i}', f'.Lfn_{seed}_{i}:', 'add a4, a0, s5', 'ret', f'.Lend_{seed}_{i}:']
        lines += [f'sw a4, {4 * (i % 8)}(s11)']
    lines += ['addi s1, s1, -1', 'bnez s1, 1b']
    gen_fw.BLOCKS[f'mixed{seed}'] = '\n    '.join(lines)
# sweep imported these mutable objects directly.
sweep.DEFAULT_CLASSES[:] = ['mixed20', 'mixed21', 'mixed22']
sys.exit(sweep.main())

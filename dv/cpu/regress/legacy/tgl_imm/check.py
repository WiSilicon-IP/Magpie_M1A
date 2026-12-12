# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import os, sys, subprocess
from pathlib import Path
sys.path.insert(0, str(Path(os.environ['MAGPIE_ROOT']) / 'dv/cpu/regress'))
from spike_commit import parse_dut_commits, parse_spike_commits, compare_commits
w = Path(os.environ['WORK'])
dut = parse_dut_commits(w / 'dut_commit.trace')
cmd = ['spike', '--isa=rv32imac_zicsr_zifencei', '--priv=m', '--pc=0x80000000', '--log-commits', '-l', '--log='+str(w/'spike.log'), '--instructions='+str(len(dut)+20), '-m0x2000:0x2000,0x80000000:0x4000', str(w/'firmware_spike.elf')]
p = subprocess.run(cmd, cwd=w, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
if p.returncode not in (0, 255): raise SystemExit('FAIL: Spike execution')
spike = parse_spike_commits(w/'spike.log', limit=len(dut), pc_base=0x80000000)
ok, message = compare_commits(dut, spike, label='tgl_imm')
print(('PASS: ' if ok else 'FAIL: ') + message)
if not ok: raise SystemExit(1)

#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Reproduce directed illegal-instruction traps and the existing seed image."""
import json, os, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
OUT = ROOT/'build/jobs/m1-mtval-04/runs'
sys.path.insert(0, str(ROOT/'dv/cpu/regress/riscvdv'))
import runner as r
r.verilator_bin = lambda: ROOT/"build/jobs/m1-mtval-04/simv"
CASES = {'c_fld':(0x2000,2), 'c_addi4spn':(0x0004,2), 'c_lui':(0x6181,2), 'c_addi16sp':(0x6101,2), 'c_slli':(0x1082,2), 'c_jr':(0x8002,2), 'illegal_32':(0x0000007b,4)}
TEMPLATE = '''.section .text
.globl _start
_start:
  la t0, handler
  csrw mtvec, t0
fault:
  {directive} 0x{encoding:x}
resume:
  j write_tohost
.align 2
handler:
  csrr t1, mtval
  csrr t2, mepc
  csrr t3, mcause
  la t0, resume
  csrw mepc, t0
  mret
.globl write_tohost
write_tohost:
  la t0, tohost
  li t1, 1
  sw t1, 0(t0)
1: j 1b
.section .data
.align 3
.globl tohost
tohost: .dword 0
'''
def execute(name, source):
    work=OUT/name; work.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source, work/'firmware.S')
    r.build_firmware(work)
    completed,status=r.run_dut(work,2000000)
    dut=r.parse_dut_commits(work/'dut_commit.trace')
    wt=r.elf_symbol(work,'write_tohost')
    dut=next((dut[:i+1] for i,c in enumerate(dut) if c['pc']==wt),dut)
    r.run_spike(work,max(len(dut)*8+20000,100000))
    spike=r.parse_spike_commits(work/'spike.log',limit=len(dut),pc_base=0,stop_instrs=set(),normalize_wdata_base=False)
    r.write_commit_csv(work/'spike_commit.trace',spike)
    ok,msg=r.compare_commits(dut,spike,label=name)
    mismatches=[]
    for i,(d,s) in enumerate(zip(dut,spike)):
        same,detail=r.compare_commits([d],[s],label=name)
        if not same: mismatches.append({'index':i,'detail':detail,'dut':d,'spike':s})
    data={'name':name,'dut_completed':completed,'dut_status':status,'dut_commits':len(dut),'spike_commits_compared':len(spike),'lockstep_pass':ok,'detail':msg,'mismatches':mismatches,'dut_traps':r.trap_rows(work/'dut_trap.trace'),'spike_traps':r.spike_exceptions(work/'spike.log')}
    (work/'result.json').write_text(json.dumps(data,indent=2)+'\n')
    print(name, status, len(dut),len(spike),ok,msg,flush=True)
    return data
OUT.mkdir(parents=True,exist_ok=True)
for name,(encoding,size) in CASES.items():
    src=HERE/(name+'.S'); src.write_text(TEMPLATE.format(directive='.2byte' if size==2 else '.4byte',encoding=encoding))
    execute(name,src)
execute('seed_2026090011',ROOT/'build/sim/m1-riscvdv-02/runs/seed_2026090011/firmware.S')

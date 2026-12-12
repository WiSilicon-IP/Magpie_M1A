#!/usr/bin/env python3
"""Independent small programs; traces and results are retained in build/sim/v1-pmp."""
import argparse, json, os, subprocess, sys
from pathlib import Path
R=Path(__file__).resolve().parents[5]; W=Path(os.environ.get('WORK', R/'build/sim/pmp-lr')); D=R/'dv/cpu/regress/riscvdv'
sys.path[:0]=[str(D),str(R/'dv/cpu/regress')]
import runner
runner.ISA = "rv32imac_zicsr_zifencei"
runner.SPIKE_ISA = "rv32imac_zicsr_zifencei"
from spike_commit import parse_dut_commits,parse_spike_commits,compare_commits,write_commit_csv

def build(n):
    w=W/f'n{n}'; w.mkdir(parents=True,exist_ok=True)
    rtl=[str(R/x) for x in (R/'rtl/filelist.f').read_text().split() if x.endswith('.v') and 'cpu_m1_top' not in x]
    cmd=['vcs','-full64','+vcs+lic+wait','-sverilog','-timescale=1ns/1ns',f'+incdir+{R}/rtl','-top','tb_riscvdv_lockstep','-o','simv',f'-pvalue+tb_riscvdv_lockstep.dut.PMP_ENTRIES={n}',f'-pvalue+tb_riscvdv_lockstep.dut.RV32A=1',*rtl,str(D/'tb_riscvdv_lockstep.v')]
    with (w/'build.log').open('w') as f: subprocess.run(cmd,cwd=w,stdout=f,stderr=subprocess.STDOUT,check=True)

def body(case):
    a=[]
    def w(c,v): a.extend([f'li x5, {v}',f'csrw {c:#x}, x5','nop','nop','nop','nop'])
    def r(c): a.extend([f'csrr x6, {c:#x}','nop','nop'])
    if case.startswith('match_'):
        _, mode, op, permission = case.split('_')
        # Target is in RAM, or a tiny function isolated on a 16-byte boundary.
        a += ['la x10, target' if op == 'fetch' else 'li x10, 0x30000']
        if mode == 'tor':
            a += ['srli x5,x10,2', 'csrw 0x3b0,x5', 'addi x5,x5,4', 'csrw 0x3b1,x5']
            cfg = (0x88 | (7 if permission == 'allow' else 0)) << 8
        else:
            a += ['srli x5,x10,2']
            if mode in ('napot','priority'): a += ['ori x5,x5,1']
            a += ['csrw 0x3b0,x5']
            if mode == 'priority': a += ['csrw 0x3b1,x5']
            cf = (0x10 if mode == 'na4' else 0x18) | (0 if permission == 'unlocked' else 0x80) | (7 if permission == 'allow' else 0)
            cfg = cf | ((0x9800 if permission == 'allow' else 0x9f00) if mode == 'priority' else 0)
        a += [f'li x5,{cfg}', 'csrw 0x3a0,x5', 'nop', 'nop', 'nop', 'nop', 'la x20, 1f']
        a += [{'load':'lw x11,0(x10)', 'store':'sw x0,0(x10)', 'fetch':'jalr x1,0(x10)', 'straddle':'lw x11,2(x10)'}[op], '1:', 'addi x21,x21,0', 'addi x22,x22,0']
    elif case in ('lr_misaligned', 'sc_misaligned', 'amo_misaligned'):
        a += ['li x10,0x1001', 'la x20,1f', {'lr_misaligned':'lr.w x11,(x10)', 'sc_misaligned':'sc.w x11,x0,(x10)', 'amo_misaligned':'amoadd.w x11,x0,(x10)'}[case], '1:', 'nop']
    elif case=='reserved':
        for v in ('0x02', '0x06', '0x1e'):
            w(0x3a0,v); r(0x3a0)
    elif case=='cfg_word1':
        for v in ('0x19191919','0x1d1d1d1d','0xffffffff'):
            w(0x3a1,v); r(0x3a1)
    elif case=='cfg_ones':
        w(0x3a0,'0xffffffff'); r(0x3a0)
    elif case=='cfg_probe':
        for i in range(4):
            w(0x3a0+i,'0x19191919'); r(0x3a0+i); w(0x3a0+i,'0')
    elif case=='addr':
        for i in range(16):
            for v in ['0xffffffff','0x55555555','0xaaaaaaaa']:
                w(0x3b0+i,v); r(0x3b0+i)
    elif case=='cfg':
        for i in range(4):
            for v in ['0x1f1d1b19','0x02020202','0xffffffff']:
                w(0x3a0+i,v); r(0x3a0+i)
    elif case=='alias':
        for i in range(8):
            w(0x3b0+i,'0x12345678'); w(0x3b8+i,'0xabcdef01'); r(0x3b0+i); r(0x3b8+i)
    elif case=='lock':
        w(0x3b0,'0x12345678'); w(0x3a0,'0x80'); w(0x3b0,'0x55555555'); r(0x3b0); w(0x3a0,'0'); r(0x3a0)
    elif case=='tor_cross':
        w(0x3b3,'0x12345678'); w(0x3b4,'0x12345679'); w(0x3a1,'0x88'); w(0x3b3,'0x55555555'); r(0x3b3); w(0x3b4,'0x55555555'); r(0x3b4); w(0x3a1,'0'); r(0x3a1)
    elif case=='tor_lock':
        w(0x3b0,'0x12345678'); w(0x3b1,'0x12345679'); w(0x3a0,'0x8800'); w(0x3b0,'0x55555555'); r(0x3b0)
    else: raise ValueError(case)
    return '\n'.join(a)

def run(n,case):
    w=W/f'n{n}'/case; w.mkdir(parents=True,exist_ok=True)
    setup = 'la x5, trap_handler\ncsrw mtvec,x5\nli x21,0\nli x22,0\n' if case.startswith('match_') or case.endswith('_misaligned') else ''
    tail = '\n.balign 16\ntarget:\nret\n.balign 16\ntrap_handler:\ncsrr x21,mcause\ncsrr x22,mtval\ncsrw mepc,x20\nmret\n'
    (w/'firmware.S').write_text('.option norvc\n.section .text\n.globl _start\n_start:\n'+setup+body(case)+'\n.globl write_tohost\nwrite_tohost:\nla x5,tohost\nli x6,1\nsw x6,0(x5)\n1: j 1b\n'+tail+'\n.section .data\n.balign 8\n.globl tohost\ntohost: .dword 0\n')
    runner.WORK=W/f'n{n}'; runner.build_firmware(w)
    done,msg=runner.run_dut(w,300000)
    spike=runner.SPIKE; wrapper=w/'spike.sh'; wrapper.write_text(f'#!/bin/sh\nexec {spike} --pmpregions={n} "$@"\n'); wrapper.chmod(0o755); runner.SPIKE=wrapper
    try: runner.run_spike(w,100000)
    finally: runner.SPIKE=spike
    dut=parse_dut_commits(w/'dut_commit.trace'); end=runner.elf_symbol(w,'write_tohost')
    for i,c in enumerate(dut):
        if c['pc']==end: dut=dut[:i+1]; break
    sp=parse_spike_commits(w/'spike.log',limit=len(dut),pc_base=0,normalize_wdata_base=False)
    write_commit_csv(w/'spike_commit.trace',sp)
    ok,message=compare_commits(dut,sp,label=case)
    if case.endswith('_misaligned'):
        import csv
        traps = [row for row in csv.DictReader((w/'dut_trap.trace').open()) if row['event'] == 'enter']
        expected = 4 if case == 'lr_misaligned' else 6
        spike_trap = 'trap_load_address_misaligned' if expected == 4 else 'trap_store_address_misaligned'
        if len(traps) != 1 or int(traps[0]['mcause'], 16) != expected or spike_trap not in (w/'spike.log').read_text():
            ok=False; message += f'; expected cause {expected}, observed {traps}, Spike {spike_trap}'
    if case.startswith('match_'):
        mode,op,permission=case.split('_')[1:]
        expected = 0 if permission in ('allow','unlocked') else 1
        if op == 'straddle': expected = 1  # naturally misaligned access
        traps = [line for line in (w/'dut_trap.trace').read_text().splitlines()[1:] if ',enter,' in line]
        if len(traps) != expected:
            ok=False; message += f'; expected {expected} trap(s), observed {len(traps)}'
    result={'n':n,'case':case,'status':'PASS' if done and ok else 'FAIL','message':message,'dut_completed':done,'commits':len(dut),'spike_commits':len(sp)}
    (w/'result.json').write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result),flush=True)
    return result['status']=='PASS'

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--build',action='store_true'); p.add_argument('--n',type=int,required=True); p.add_argument('--case',default='addr'); a=p.parse_args()
    if a.build: build(a.n)
    else: sys.exit(0 if run(a.n,a.case) else 1)

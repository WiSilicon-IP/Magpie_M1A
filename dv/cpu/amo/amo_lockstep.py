#!/usr/bin/env python3.12
"""m1a3 RV32A directed programs (RV32A = 1, PMP_ENTRIES = 8), compared commit by commit with Spike
(rv32imac, --pmpregions=8) through the riscv-dv lockstep flow (DUT and Spike at 0x1000, tohost exit).

Traps record mcause / mtval in x21 / x22 and return to x20 (compared through the commit trace); each
case also checks the expected number of traps.

M1A rules that are stricter than Spike (reservation cleared by a committed store to the reserved word
and by any AMO) cannot use Spike as the reference: those cases ("m1a_*") only check the DUT, i.e. that
the SC commit writes rd = 1.

  amo_lockstep.py <work> [--jobs 4] [--m1a3 <tree>] [--cases ...]
"""
import argparse
import csv
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R = Path(__file__).resolve().parents[3]   # repo root (works in any worktree)
D = R / 'dv/cpu/regress/riscvdv'
sys.path[:0] = [str(D), str(R / 'dv/cpu/regress')]
import runner  # noqa: E402
from spike_commit import compare_commits, parse_dut_commits, parse_spike_commits, write_commit_csv  # noqa: E402

runner.ISA = 'rv32imac_zba_zbb_zbs_zicond_zicsr_zifencei'
runner.SPIKE_ISA = 'rv32imac_zba_zbb_zbs_zicond_zicsr_zifencei_zicntr'
A = 0x30000          # data words used by the programs (inside the 0x1000 + 256 KB memory)

OPS = ['amoadd.w', 'amoswap.w', 'amoxor.w', 'amoor.w', 'amoand.w', 'amomin.w', 'amomax.w', 'amominu.w', 'amomaxu.w']
VALS = [(5, 7), (-3, 4), (0x7fffffff, 1), (-0x80000000, -1), (0x1234, 0x1234)]


def prog(case: str) -> tuple[list[str], int]:
    """Program lines and the expected number of traps."""
    a = [f'li x10, {A:#x}', f'li x11, {A + 4:#x}', 'la x20, 9f']
    traps = 0
    if case.startswith('ops_'):
        op = case[4:].replace('_', '.')
        for i, (m, v) in enumerate(VALS):
            a += [f'li x5, {m}', 'sw x5, 0(x10)', f'li x6, {v}', f'{op} x7, x6, (x10)', 'lw x8, 0(x10)',
                  f'{op} x0, x6, (x10)', 'lw x9, 0(x10)']
    elif case == 'lrsc_basic':
        a += ['li x5, 11', 'sw x5, 0(x10)',
              'lr.w x6, (x10)', 'addi x7, x6, 1', 'sc.w x8, x7, (x10)', 'lw x9, 0(x10)',     # success
              'sc.w x12, x7, (x10)',                                                         # no reservation
              'lr.w x6, (x10)', 'sc.w x13, x7, (x11)', 'sc.w x14, x7, (x10)',               # other word, then cleared
              'lr.w x6, (x10)', 'add x15, x6, x6', 'mul x16, x15, x15', 'sc.w x17, x16, (x10)', 'lw x18, 0(x10)',
              'lr.w x6, (x11)', 'lw x19, 0(x10)', 'sc.w x23, x6, (x11)']                     # load does not clear
    elif case == 'lrsc_trap':
        a += ['la x5, 1f', 'lr.w x6, (x10)', 'mv x20, x5', 'ecall', '1:', 'sc.w x8, x6, (x10)', 'la x20, 9f']
        traps = 1
    elif case == 'misaligned':
        a += ['la x20, 1f', f'li x12, {A + 2:#x}', 'lr.w x6, (x12)', '1:', 'la x20, 2f', f'li x12, {A + 1:#x}',
              'sc.w x6, x0, (x12)', '2:', 'mv x13, x21', 'la x20, 3f', f'li x12, {A + 2:#x}', 'amoadd.w x6, x0, (x12)',
              '3:', 'mv x14, x21', 'la x20, 9f']
        traps = 3
    elif case == 'hazard':
        a += ['li x5, 3', 'sw x5, 0(x10)', 'la x12, 1f', 'lw x13, 0(x12)', 'amoadd.w x14, x13, (x10)',
              'add x15, x14, x14', 'lw x16, 0(x10)', 'mul x17, x16, x16', 'amoswap.w x18, x17, (x10)',
              'amoadd.w x18, x18, (x10)', 'lw x19, 0(x10)', 'lr.w x23, (x10)', 'sc.w x24, x23, (x10)',
              'addi x25, x24, 5', 'j 9f', '.balign 4', '1: .word 0x40']
    elif case == 'ordering':
        a += ['li x5, 100', 'sw x5, 0(x10)', 'amoadd.w x6, x5, (x10)', 'lw x7, 0(x10)', 'sw x7, 4(x10)',
              'amoxor.w x8, x7, (x11)', 'lw x9, 4(x10)', 'sb x5, 1(x10)', 'amoor.w x12, x0, (x10)',
              'sh x5, 2(x10)', 'lr.w x13, (x10)', 'sc.w x14, x5, (x10)', 'lbu x15, 1(x10)', 'lw x16, 0(x10)']
    elif case.startswith('pmp_'):
        # NA4 at A, locked: pmp_ro read-only, pmp_none no access
        cfg = 0x91 if case == 'pmp_ro' else 0x90
        a += ['srli x5, x10, 2', 'csrw pmpaddr0, x5', f'li x5, {cfg:#x}', 'csrw pmpcfg0, x5']
        for i, ins in enumerate(['lr.w x6, (x10)', 'sc.w x7, x0, (x10)', 'amoadd.w x8, x0, (x10)', 'lw x9, 0(x10)']):
            a += [f'la x20, 1{i}f', ins, f'1{i}:', f'mv x{12 + i}, x21', f'mv x{24 + i}, x22', 'li x21, 0']
        a += ['la x20, 9f']
        traps = 2 if case == 'pmp_ro' else 4    # read-only: SC and AMO fault, LR and LW do not
    elif case == 'm1a_store_clears':
        a += ['lr.w x6, (x10)', 'sw x6, 0(x10)', 'sc.w x7, x6, (x10)', 'lw x8, 0(x10)']
    elif case == 'm1a_amo_clears':
        a += ['lr.w x6, (x10)', 'amoadd.w x0, x0, (x11)', 'sc.w x7, x6, (x10)']
    else:
        raise ValueError(case)
    return a + ['9:'], traps


TAIL = r'''
.balign 16
trap_handler:
csrr x21,mcause
csrr x22,mtval
csrw mepc,x20
mret
'''


def build(work: Path, m1a3: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    cmd = ['vcs', '-full64', '+vcs+lic+wait', '-sverilog', '-q', '-timescale=1ns/1ns',
           '-f', 'rtl/core.f', 'dv/cpu/tb_m1a3_riscvdv.sv', '-top', 'tb_m1a3_riscvdv',
           '-pvalue+tb_m1a3_riscvdv.dut.RV32A=1', '-pvalue+tb_m1a3_riscvdv.dut.PMP_ENTRIES=8',
           '-Mdir=' + str(work / 'csrc'), '-o', str(work / 'simv')]
    with (work / 'build.log').open('w') as f:
        subprocess.run(cmd, cwd=m1a3, stdout=f, stderr=subprocess.STDOUT, check=True)
    return work / 'simv'


def run(work: Path, case: str) -> dict:
    w = work / case
    w.mkdir(parents=True, exist_ok=True)
    lines, expected = prog(case)
    (w / 'firmware.S').write_text(
        '.option norvc\n.section .text\n.globl _start\n_start:\nla x5, trap_handler\ncsrw mtvec,x5\nli x21,0\nli x22,0\n'
        + '\n'.join(lines) +
        '\n.globl write_tohost\nwrite_tohost:\nla x5,tohost\nli x6,1\nsw x6,0(x5)\n1: j 1b\n' + TAIL +
        '\n.section .data\n.balign 8\n.globl tohost\ntohost: .dword 0\n')
    runner.build_firmware(w)
    done, msg = runner.run_dut(w, 300000)
    dut = parse_dut_commits(w / 'dut_commit.trace')
    end = runner.elf_symbol(w, 'write_tohost')
    for i, c in enumerate(dut):
        if c['pc'] == end:
            dut = dut[:i + 1]
            break
    traps = [row for row in csv.DictReader((w / 'dut_trap.trace').open()) if row['event'] == 'enter']
    if case.startswith('m1a_'):
        sc = [c for c in dut if (c['instr'] & 0xf800707f) == 0x1800202f]
        ok = len(sc) == 1 and sc[0]['wdata'] == 1
        message = f'M1A rule: SC rd = {sc[0]["wdata"] if sc else None} (expected 1, no Spike reference)'
        sp = []
    else:
        runner.run_spike(w, 100000)
        sp = parse_spike_commits(w / 'spike.log', limit=len(dut), pc_base=0, normalize_wdata_base=False)
        write_commit_csv(w / 'spike_commit.trace', sp)
        ok, message = compare_commits(dut, sp, label=case)
    if len(traps) != expected:
        ok = False
        message += f'; expected {expected} trap(s), observed {len(traps)}'
    result = {'case': case, 'status': 'PASS' if done and ok else 'FAIL', 'message': message,
              'dut_completed': done, 'commits': len(dut), 'spike_commits': len(sp),
              'traps': [(t['mcause'], t['mtval']) for t in traps]}
    (w / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


CASES = ([f'ops_{o.replace(".", "_")}' for o in OPS] +
         ['lrsc_basic', 'lrsc_trap', 'misaligned', 'hazard', 'ordering', 'pmp_ro', 'pmp_none',
          'm1a_store_clears', 'm1a_amo_clears'])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('work')
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--m1a3', default=str(R))
    ap.add_argument('--cases', nargs='*')
    ap.add_argument('--dlat', type=int, default=0, help='data response latency (cycles)')
    ap.add_argument('--deny', type=int, default=0, help='data grant denial probability (percent)')
    a = ap.parse_args()
    work = Path(a.work).resolve()
    runner.WORK = work
    os.environ['RISCVDV_DLAT'] = str(a.dlat)
    runner.SIM_ARGS = f'+DGNT_DENY={a.deny}'
    simv = build(work, Path(a.m1a3))
    runner.verilator_bin = lambda: simv
    wrapper = work / 'spike.sh'
    wrapper.write_text(f'#!/bin/sh\nexec {runner.SPIKE} --pmpregions=8 "$@"\n')
    wrapper.chmod(0o755)
    runner.SPIKE = wrapper
    cases = [c for c in CASES if not a.cases or c in a.cases]
    with ThreadPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(lambda c: run(work, c), cases))
    passed = sum(r['status'] == 'PASS' for r in rows)
    tests = [{'test': r['case'], 'status': r['status'], 'rc': 0 if r['status'] == 'PASS' else 1,
              'detail': r['message'][:300]} for r in rows]
    (work / 'results.json').write_text(json.dumps({'passed': passed, 'total': len(rows), 'tests': tests}, indent=1) + '\n')
    for r in rows:
        if r['status'] != 'PASS':
            print('FAIL', r['case'], r['message'][:220], r['traps'])
    print(f'm1a3 amo lockstep: {passed}/{len(rows)} PASS')
    return 0 if passed == len(rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())

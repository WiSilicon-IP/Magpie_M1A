#!/usr/bin/env python3.12
"""m1a3 PMP directed programs, each compared commit by commit with Spike (--pmpregions = PMP_ENTRIES).

Adapted from dv/cpu/regress/legacy/pmp_lr_errata/directed.py (M1A v1.x): same riscv-dv lockstep flow
(DUT and Spike both at 0x1000, tohost exit), the DUT is tb_m1a3_riscvdv with PMP_ENTRIES = n.
Every PMP case records mcause / mtval of each trap in x21 / x22 (compared with Spike through the
commit trace) and checks the expected number of traps.

m1a3-specific cases (besides the v1.x CSR and match cases):
  fetch_straddle : a 32-bit instruction whose second half is in a locked no-execute region
                   (mtval = pc + 2)
  sync_fetch     : the instruction right after the pmpcfg write is in the new no-execute region
                   (the write must refetch it: PMP takes effect synchronously)
  sync_load      : load right after the pmpcfg write, no padding

  pmp_lockstep.py <work> [--n 4 8] [--jobs 4]
"""
import argparse
import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R = Path(__file__).resolve().parents[3]   # repo root (works in any worktree)
D = R / 'dv/cpu/regress/riscvdv'
sys.path[:0] = [str(D), str(R / 'dv/cpu/regress')]
import runner  # noqa: E402
from spike_commit import compare_commits, parse_dut_commits, parse_spike_commits, write_commit_csv  # noqa: E402

CSR_CASES = ['reserved', 'cfg_ones', 'lock', 'tor_lock', 'cfg_word1', 'tor_cross']
MATCH_CASES = [f'match_{m}_{o}_{p}' for m in ('tor', 'na4', 'napot', 'priority')
               for o in ('load', 'store', 'fetch') for p in ('allow', 'deny', 'unlocked')]
M1A3_CASES = ['fetch_straddle', 'sync_fetch', 'sync_load', 'sync_store']


def build(work: Path, n: int, m1a3: Path = R) -> Path:
    w = work / f'n{n}'
    w.mkdir(parents=True, exist_ok=True)
    cmd = ['vcs', '-full64', '+vcs+lic+wait', '-sverilog', '-q', '-timescale=1ns/1ns',
           '-f', 'rtl/core.f', 'dv/cpu/tb_m1a3_riscvdv.sv', '-top', 'tb_m1a3_riscvdv',
           f'-pvalue+tb_m1a3_riscvdv.dut.PMP_ENTRIES={n}', '-Mdir=' + str(w / 'csrc'), '-o', str(w / 'simv')]
    with (w / 'build.log').open('w') as f:
        subprocess.run(cmd, cwd=m1a3, stdout=f, stderr=subprocess.STDOUT, check=True)
    return w / 'simv'


def body(case: str) -> tuple[str, int | None]:
    """Program body and the expected number of traps (None: CSR case, no trap check)."""
    a = []

    def w(c, v):
        a.extend([f'li x5, {v}', f'csrw {c:#x}, x5', 'nop', 'nop', 'nop', 'nop'])

    def r(c):
        a.extend([f'csrr x6, {c:#x}', 'nop', 'nop'])

    if case.startswith('match_'):
        _, mode, op, permission = case.split('_')
        a += ['la x10, target' if op == 'fetch' else 'li x10, 0x30000']
        if mode == 'tor':
            a += ['srli x5,x10,2', 'csrw 0x3b0,x5', 'addi x5,x5,4', 'csrw 0x3b1,x5']
            # entry 1 = TOR [pmpaddr0, pmpaddr1); L only when locked (the v1.x generator always set L)
            cfg = (0x08 | (0 if permission == 'unlocked' else 0x80) | (7 if permission == 'allow' else 0)) << 8
        else:
            a += ['srli x5,x10,2']
            if mode in ('napot', 'priority'):
                a += ['ori x5,x5,1']
            a += ['csrw 0x3b0,x5']
            if mode == 'priority':
                a += ['csrw 0x3b1,x5']
            cf = (0x10 if mode == 'na4' else 0x18) | (0 if permission == 'unlocked' else 0x80) | (7 if permission == 'allow' else 0)
            cfg = cf | ((0x9800 if permission == 'allow' else 0x9f00) if mode == 'priority' else 0)
        a += [f'li x5,{cfg}', 'csrw 0x3a0,x5', 'nop', 'nop', 'nop', 'nop', 'la x20, 1f']
        a += [{'load': 'lw x11,0(x10)', 'store': 'sw x0,0(x10)', 'fetch': 'jalr x1,0(x10)'}[op],
              '1:', 'addi x21,x21,0', 'addi x22,x22,0']
        return '\n'.join(a), (0 if permission in ('allow', 'unlocked') else 1)
    if case == 'fetch_straddle':
        # straddle_blk: locked NA4 no-execute word; the 32-bit instruction at straddle_blk - 2
        a += ['la x10, straddle_blk', 'srli x5,x10,2', 'csrw 0x3b0,x5', 'li x5,0x90', 'csrw 0x3a0,x5',
              'nop', 'nop', 'la x20, 1f', 'la x11, straddle_insn', 'jalr x1,0(x11)', '1:', 'addi x21,x21,0']
        return '\n'.join(a), 1
    if case == 'sync_fetch':
        # the NA4 word at 2f becomes no-execute by the csrw right before it
        a += ['la x10, 2f', 'srli x5,x10,2', 'csrw 0x3b0,x5', 'li x5,0x90', 'la x20, 3f',
              '.balign 4', 'csrw 0x3a0,x5', '2:', 'addi x23,x23,1', '3:', 'addi x21,x21,0']
        return '\n'.join(a), 1
    if case in ('sync_load', 'sync_store'):
        op = 'lw x11,0(x10)' if case == 'sync_load' else 'sw x10,0(x10)'
        a += ['li x10, 0x30000', 'srli x5,x10,2', 'csrw 0x3b0,x5', 'li x5,0x90', 'la x20, 1f',
              'csrw 0x3a0,x5', op, '1:', 'addi x21,x21,0']
        return '\n'.join(a), 1
    if case == 'reserved':
        for v in ('0x02', '0x06', '0x1e'):
            w(0x3a0, v); r(0x3a0)
    elif case == 'cfg_word1':
        for v in ('0x19191919', '0x1d1d1d1d', '0xffffffff'):
            w(0x3a1, v); r(0x3a1)
    elif case == 'cfg_ones':
        w(0x3a0, '0xffffffff'); r(0x3a0)
    elif case == 'lock':
        w(0x3b0, '0x12345678'); w(0x3a0, '0x80'); w(0x3b0, '0x55555555'); r(0x3b0); w(0x3a0, '0'); r(0x3a0)
    elif case == 'tor_cross':
        w(0x3b3, '0x12345678'); w(0x3b4, '0x12345679'); w(0x3a1, '0x88'); w(0x3b3, '0x55555555'); r(0x3b3)
        w(0x3b4, '0x55555555'); r(0x3b4); w(0x3a1, '0'); r(0x3a1)
    elif case == 'tor_lock':
        w(0x3b0, '0x12345678'); w(0x3b1, '0x12345679'); w(0x3a0, '0x8800'); w(0x3b0, '0x55555555'); r(0x3b0)
    else:
        raise ValueError(case)
    return '\n'.join(a), None


TAIL = r'''
.balign 16
target:
ret
.balign 16
straddle_pre:
.option rvc
c.nop
c.nop
c.nop
c.nop
c.nop
c.nop
c.nop
.option norvc
straddle_insn:
addi x24,x24,1
ret
.balign 16
trap_handler:
csrr x21,mcause
csrr x22,mtval
csrw mepc,x20
mret
'''


def run(work: Path, simv: Path, n: int, case: str) -> dict:
    w = work / f'n{n}' / case
    w.mkdir(parents=True, exist_ok=True)
    prog, expected = body(case)
    setup = 'la x5, trap_handler\ncsrw mtvec,x5\nli x21,0\nli x22,0\n' if expected is not None else ''
    (w / 'firmware.S').write_text(
        '.option norvc\n.section .text\n.globl _start\n_start:\n' + setup + prog +
        '\n.globl write_tohost\nwrite_tohost:\nla x5,tohost\nli x6,1\nsw x6,0(x5)\n1: j 1b\n' + TAIL +
        '\n.equ straddle_blk, straddle_insn + 2\n'
        '\n.section .data\n.balign 8\n.globl tohost\ntohost: .dword 0\n')
    # runner.verilator_bin / runner.SPIKE are set once per n in main() (shared by the worker threads)
    runner.build_firmware(w)
    done, msg = runner.run_dut(w, 300000)
    runner.run_spike(w, 100000)
    dut = parse_dut_commits(w / 'dut_commit.trace')
    end = runner.elf_symbol(w, 'write_tohost')
    for i, c in enumerate(dut):
        if c['pc'] == end:
            dut = dut[:i + 1]
            break
    sp = parse_spike_commits(w / 'spike.log', limit=len(dut), pc_base=0, normalize_wdata_base=False)
    write_commit_csv(w / 'spike_commit.trace', sp)
    ok, message = compare_commits(dut, sp, label=case)
    traps = [row for row in csv.DictReader((w / 'dut_trap.trace').open()) if row['event'] == 'enter']
    if expected is not None and len(traps) != expected:
        ok = False
        message += f'; expected {expected} trap(s), observed {len(traps)}'
    result = {'n': n, 'case': case, 'status': 'PASS' if done and ok else 'FAIL', 'message': message,
              'dut_completed': done, 'commits': len(dut), 'spike_commits': len(sp),
              'traps': [(t['mcause'], t['mtval']) for t in traps]}
    (w / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('work')
    ap.add_argument('--n', type=int, nargs='+', default=[4, 8])
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--m1a3', default=str(R), help='checkout to build (e.g. a mutated copy)')
    ap.add_argument('--cases', nargs='*', help='run only these cases')
    a = ap.parse_args()
    work = Path(a.work).resolve()
    runner.WORK = work
    rows = []
    spike = runner.SPIKE
    for n in a.n:
        simv = build(work, n, Path(a.m1a3))
        wrapper = work / f'n{n}' / 'spike.sh'
        wrapper.write_text(f'#!/bin/sh\nexec {spike} --pmpregions={n} "$@"\n')
        wrapper.chmod(0o755)
        runner.SPIKE = wrapper
        runner.verilator_bin = lambda simv=simv: simv
        cases = CSR_CASES + MATCH_CASES + M1A3_CASES
        if a.cases:
            cases = [c for c in cases if c in a.cases]
        if n < 8:
            cases = [c for c in cases if c not in ('cfg_word1', 'tor_cross')]
        with ThreadPoolExecutor(a.jobs) as ex:
            rows += list(ex.map(lambda c: run(work, simv, n, c), cases))
    passed = sum(r['status'] == 'PASS' for r in rows)
    tests = [{'test': f"n{r['n']}/{r['case']}", 'status': r['status'], 'rc': 0 if r['status'] == 'PASS' else 1,
              'detail': r['message'][:300]} for r in rows]
    (work / 'results.json').write_text(json.dumps({'passed': passed, 'total': len(rows), 'tests': tests}, indent=1) + '\n')
    for r in rows:
        if r['status'] != 'PASS':
            print('FAIL', f"n{r['n']}/{r['case']}", r['message'][:200], r['traps'])
    print(f'm1a3 pmp lockstep: {passed}/{len(rows)} PASS')
    return 0 if passed == len(rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())

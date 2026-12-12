#!/usr/bin/python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Interrupt x instruction-class x wait-state sweep (see README.md).
Usage: sweep.py --simv SIMV --work DIR [--jobs N] [--classes a,b] [--lat 0:0,1:0,...] [--sim-extra '...']"""
import argparse, concurrent.futures, csv, json, os, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / 'dv/cpu/regress'))
sys.path.insert(0, str(HERE))
from spike_commit import parse_spike_commits  # noqa: E402
sys.path.insert(0, str(ROOT / 'flow/lib'))
os.environ['MAGPIE_NPROC'] = '64'
os.environ['MAGPIE_LOAD_FRAC'] = '0.703125'
from throttle import wait_for_load, DEFAULT_JOBS  # noqa: E402  shared CPU-load throttle
from gen_fw import BLOCKS, DEFAULT_CLASSES, program  # noqa: E402

LATS = [(0, 0), (1, 0), (0, 1), (2, 2), (4, 1), (1, 4), (3, 3)]
SRC_CAUSE = {0: 0x80000003, 1: 0x80000007, 2: 0x8000000B}
SRC_NAME = {0: 'msip', 1: 'mtip', 2: 'meip'}
MRET = 0x30200073

def sh(cmd, cwd, log=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if log: Path(log).write_text(p.stdout + p.stderr)
    if p.returncode: raise RuntimeError(f'{cmd[0]} rc={p.returncode}: {(p.stdout + p.stderr)[-800:]}')
    return p.stdout

def build_fw(cls, d):
    d.mkdir(parents=True, exist_ok=True)
    (d / 'firmware.S').write_text(program(cls))
    sh(['riscv64-unknown-elf-gcc', '-march=rv32imac_zicsr', '-mabi=ilp32', '-nostdlib', '-nostartfiles', '-ffreestanding',
        f'-Wl,-T,{HERE}/firmware.lds', '-o', 'firmware.elf', 'firmware.S'], d)
    sh(['riscv64-unknown-elf-objcopy', '-O', 'binary', 'firmware.elf', 'firmware.bin'], d)
    b = (d / 'firmware.bin').read_bytes(); b += bytes(-len(b) % 4)
    (d / 'firmware.hex').write_text(''.join(f'{int.from_bytes(b[i:i+4], "little"):08x}\n' for i in range(0, len(b), 4)))
    sh(['riscv64-unknown-elf-objdump', '-d', 'firmware.elf'], d, d / 'firmware.disasm')
    syms = {p[2]: int(p[0], 16) for p in (l.split() for l in sh(['riscv64-unknown-elf-nm', 'firmware.elf'], d).splitlines()) if len(p) == 3}
    return syms

def parse_events(path):
    ev = []
    for line in Path(path).read_text().splitlines():
        f = line.split(',')
        if f[0] == 'C': ev.append(('C', int(f[1]), int(f[2], 16), int(f[3], 16), int(f[4]), int(f[5], 16)))
        elif f[0] == 'E': ev.append(('E', int(f[1]), int(f[2], 16), int(f[3], 16), int(f[4], 16)))
        elif f[0] == 'W': ev.append(('W', int(f[1]), int(f[2], 16), int(f[3], 16), int(f[4], 16)))
        elif f[0] == 'A': ev.append(('A', int(f[1])))
        elif f[0] == 'B': ev.append(('B', int(f[1]), int(f[2])))
    return ev

def run_point(simv, d, syms, ilat, dlat, src, cyc, extra, tag, slow_lat=0):
    evt = d / f'ev_{tag}.csv'
    args = [str(simv), '-no_save', f'+HEX={d}/firmware.hex', f'+EVT={evt}', f'+STOP_ADDR={syms["tohost"]:08x}',
            f'+BLK_START={syms["blk_start"]:08x}', f'+BLK_END={syms["blk_end"]:08x}', f'+ILAT={ilat}', f'+DLAT={dlat}',
            f'+IRQ_SRC={src}', f'+IRQ_CYCLE={cyc}', f'+SLOW_START={syms["data"]:08x}', f'+SLOW_END={syms["data"]+32 if slow_lat else 0:08x}', f'+SLOW_LAT={slow_lat}']
    extra = list(extra)
    if '-cm_name' in extra:      # unique coverage test name per point (parallel runs)
        i = extra.index('-cm_name') + 1; extra[i] = f'{extra[i]}_{d.name}_{tag}'
    args += extra + ['+vcs+lic+wait']   # queue for a license instead of failing when the server is busy
    for attempt in range(6):     # retry transient license-server connect failures with back-off
        wait_for_load()
        p = subprocess.run(args, cwd=d, capture_output=True, text=True)
        if 'DONE' in p.stdout:
            return parse_events(evt), ''
        if 'FAIL: watchdog' in p.stdout or 'icense' not in (p.stdout + p.stderr):
            break
        time.sleep(2 + 3 * attempt)
    (d / f'fail_{tag}.log').write_text(f'rc={p.returncode}\n' + p.stdout + p.stderr)
    return None, f'rc={p.returncode} ' + (p.stdout + p.stderr)[-300:].replace('\n', ' | ')

def program_stream(ev):
    """Split events into program commits/writes (interrupt handler episodes removed) + interrupt episodes."""
    commits, writes, irqs, in_irq, cur = [], [], [], False, None
    for e in ev:
        if e[0] == 'E' and e[4] >> 31:
            if in_irq: return None, None, None, 'nested interrupt entry'
            in_irq, cur = True, {'pc': e[2], 'mepc': e[3], 'cause': e[4], 'cycle': e[1], 'prog_idx': len(commits), 'dropped': 0}
            irqs.append(cur)
        elif e[0] == 'E' and not in_irq:
            # synchronous trap of a program instruction: part of the program stream (pc, 'trap', cause, mepc)
            commits.append((e[2], 'trap', e[4], e[3]))
        elif e[0] == 'C':
            if in_irq:
                cur['dropped'] += 1
                if e[3] == MRET: in_irq = False
            else:
                commits.append(e[2:6])
        elif e[0] == 'W' and not in_irq:
            writes.append(e[2:5])
    return commits, writes, irqs, None

def is_sc(instr): return (instr & 0xF800707F) == 0x1800202F
def is_lr(instr): return (instr & 0xF9F0707F) == 0x1000202F

def check_point(ref, ev, src):
    rc, rw, rirq, err = program_stream(ref)
    pc_, pw, irqs, err = program_stream(ev)
    if err: return 'FAIL', err
    if len(irqs) != 1: return 'FAIL', f'{len(irqs)} interrupt entries (expected 1)'
    q = irqs[0]
    if q['cause'] != SRC_CAUSE[src]: return 'FAIL', f'mcause {q["cause"]:08x} expected {SRC_CAUSE[src]:08x}'
    if q['prog_idx'] < len(pc_) and pc_[q['prog_idx']][0] != q['mepc']:
        return 'FAIL', f'mepc {q["mepc"]:08x} but next program commit pc {pc_[q["prog_idx"]][0]:08x}'
    for i, (a, b) in enumerate(zip(pc_, rc)):
        if a != b and a[1] != 'trap' and b[1] != 'trap' and is_sc(a[1]) and a[0] == b[0] and b[3] == 0 and a[3] == 1:
            # SC failed although it succeeded without the interrupt. Accepted only if the interrupt was taken
            # between the matching LR and this SC (reservation loss on a trap is permitted by the A extension).
            lr_idx = max((j for j in range(i) if pc_[j][1] != 'trap' and is_lr(pc_[j][1])), default=-1)
            if lr_idx < q['prog_idx'] <= i:
                return 'PASS', f'accepted: SC at {a[0]:08x} failed after interrupt between LR (prog {lr_idx}) and SC (prog {i})'
        if a != b:
            fa = f'pc={a[0]:08x} ' + ('trap' if a[1] == 'trap' else f'rd={a[2]} wd={a[3]:08x}')
            fb = f'pc={b[0]:08x} ' + ('trap' if b[1] == 'trap' else f'rd={b[2]} wd={b[3]:08x}')
            return 'FAIL', f'commit {i}: got {fa}, ref {fb}; irq at prog idx {q["prog_idx"]} pc={q["pc"]:08x} mepc={q["mepc"]:08x}'
    if len(pc_) != len(rc): return 'FAIL', f'program commits {len(pc_)} vs ref {len(rc)} (irq pc={q["pc"]:08x} mepc={q["mepc"]:08x})'
    if pw != rw: return 'FAIL', f'bus writes differ: {len(pw)} vs ref {len(rw)} (duplicate/missing store)'
    return 'PASS', f'irq@prog{q["prog_idx"]} pc={q["pc"]:08x} mepc={q["mepc"]:08x} handler={q["dropped"]}'

def spike_check(d, syms, ref):
    rc, _, _, _ = program_stream(ref)
    rc = [c for c in rc if c[1] != 'trap']      # Spike log lists the trapping instruction differently; compare retirements
    sh([os.path.join(os.environ['RISCV'], 'bin/spike'), '--isa=rv32imac_zba_zbb_zbs_zicond_zicsr_zifencei_zicntr', '--priv=m', '--disable-dtb',
        '-m0x1000:0x40000,0xfffff000:0x1000', '--pc=0x1000', '--log-commits', '-l', f'--log={d}/spike.log',
        '--instructions=200000', 'firmware.elf'], d)
    sp = parse_spike_commits(d / 'spike.log', limit=len(rc), pc_base=0, stop_instrs=set(), normalize_wdata_base=False)
    if len(sp) != len(rc): return False, f'spike {len(sp)} commits vs DUT {len(rc)}'
    for i, (a, s) in enumerate(zip(rc, sp)):
        if (a[0], a[2], a[3]) != (s['pc'], s['rd'] if s['rd'] else 0, s['wdata'] if s['rd'] else 0):
            return False, f'idx {i}: DUT pc={a[0]:08x} rd={a[2]} wd={a[3]:08x} spike pc={s["pc"]:08x} rd={s["rd"]} wd={s["wdata"]:08x}'
    return True, f'{len(rc)} commits match Spike'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--simv', required=True); ap.add_argument('--work', required=True)
    ap.add_argument('--jobs', type=int, default=min(DEFAULT_JOBS, 4)); ap.add_argument('--classes', default=','.join(DEFAULT_CLASSES))
    ap.add_argument('--lat', default=','.join(f'{a}:{b}' for a, b in LATS)); ap.add_argument('--sim-extra', default='')
    ap.add_argument('--slow-lat', type=int, default=0)
    ap.add_argument('--step', type=int, default=1, help='IRQ injection cycle stride')
    ap.add_argument('--pre', type=int, default=8); ap.add_argument('--post', type=int, default=3)
    a = ap.parse_args()
    if not 1 <= a.jobs <= 4: ap.error('--jobs must be between 1 and 4')
    if a.slow_lat < 0: ap.error('--slow-lat must be nonnegative')
    if a.step < 1: ap.error('--step must be positive')
    work = Path(a.work); work.mkdir(parents=True, exist_ok=True)
    lats = [tuple(map(int, x.split(':'))) for x in a.lat.split(',')]
    classes = a.classes.split(',')
    extra = a.sim_extra.split()
    rows, notes = [], []
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs)
    refs = {}
    for cls in classes:
        d = work / cls; syms = build_fw(cls, d)
        for il, dl in lats:
            ev, err = run_point(a.simv, d, syms, il, dl, 0, -1, extra, f'ref_{il}_{dl}', a.slow_lat)
            if ev is None: raise SystemExit(f'reference run failed {cls} {il}:{dl}: {err}')
            b = [e for e in ev if e[0] == 'B'][0]
            if b[1] < 0 or b[2] < 0: raise SystemExit(f'{cls}: block markers not retired')
            refs[(cls, il, dl)] = (d, syms, ev, b[1], b[2])
        ok, msg = spike_check(d, syms, refs[(cls, *lats[0])][2])
        notes.append(f'{cls}: Spike reference {"OK" if ok else "MISMATCH"} — {msg}')
        if not ok: rows.append(dict(cls=cls, ilat=0, dlat=0, src='-', cycle=-1, status='FAIL', detail='Spike: ' + msg, latency=None, bound=None))
    futs = []
    for (cls, il, dl), (d, syms, ref, s, e) in refs.items():
        for src in (0, 1, 2):
            for cyc in range(max(0, s - a.pre), e + a.post + 1, a.step):
                tag = f'{il}_{dl}_{src}_{cyc}'
                futs.append(((cls, il, dl, src, cyc, ref), pool.submit(run_point, a.simv, d, syms, il, dl, src, cyc, extra, tag, a.slow_lat)))
    for (cls, il, dl, src, cyc, ref), f in futs:
        ev, err = f.result()
        st, det = ('FAIL', 'simulation did not finish: ' + err) if ev is None else check_point(ref, ev, src)
        latency = None
        bound = 64 + 4 * il + 2 * max(dl, a.slow_lat)
        # ADR-0028 (v1.2): the core defers an interrupt while WB holds a CSR write / mret / dret,
        # so an interrupt arriving at an mret is taken only after the mret redirect: two back-to-back
        # redirects, i.e. one extra fetch round trip (4 + 4*ilat). Measured excess: 4 @ ilat=3, 13 @ ilat=4.
        # Revisit when the v1.3b CSR postsync rework narrows the deferral.
        if cls == 'mret': bound += 4 + 4 * il
        if ev is not None:
            assertions = [e[1] for e in ev if e[0] == 'A']
            entries = [e[1] for e in ev if e[0] == 'E' and e[4] >> 31]
            if len(assertions) != 1 or len(entries) != 1:
                st, det = 'FAIL', f'assertions={len(assertions)} interrupt entries={len(entries)}; ' + det
            else:
                latency = entries[0] - assertions[0]
                if latency < 0 or latency > bound:
                    st, det = 'FAIL', f'latency {latency} exceeds bound {bound}; ' + det
        rows.append(dict(cls=cls, ilat=il, dlat=dl, src=SRC_NAME[src], cycle=cyc, status=st, detail=det, latency=latency, bound=bound))
        if st == 'PASS': (refs[(cls, il, dl)][0] / f'ev_{il}_{dl}_{src}_{cyc}.csv').unlink(missing_ok=True)
    with (work / 'results.csv').open('w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    # matrix: class x latency -> fails/total
    print('\n'.join(notes))
    hdr = 'class'.ljust(11) + ''.join(f'{il}:{dl}'.rjust(10) for il, dl in lats)
    print(hdr)
    for cls in classes:
        cells = []
        for il, dl in lats:
            rs = [r for r in rows if r['cls'] == cls and r['ilat'] == il and r['dlat'] == dl and r['src'] != '-']
            cells.append(f'{sum(r["status"] != "PASS" for r in rs)}/{len(rs)}'.rjust(10))
        print(cls.ljust(11) + ''.join(cells))
    fails = [r for r in rows if r['status'] != 'PASS']
    for r in fails[:15]: print('FAIL', r)
    max_latency = {cls: max((r['latency'] for r in rows if r['cls'] == cls and r.get('latency') is not None), default=None) for cls in classes}
    print('max interrupt entry latency (cycles):', max_latency)
    summary = dict(max_latency=max_latency, slow_lat=a.slow_lat, points=len(rows), fails=len(fails), classes=classes, lats=lats, notes=notes)
    (work / 'summary.json').write_text(json.dumps(summary, indent=2))
    print(f'irq_sweep: {len(rows) - len(fails)}/{len(rows)} points PASS')
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())

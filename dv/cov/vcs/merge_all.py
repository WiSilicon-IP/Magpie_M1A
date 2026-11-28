#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Merge every coverage VDB produced by the cpuv flows (module-definition merge) and report.

Sources (whatever exists):
  flow/sim/work/m1-coverage-03/vdb/*.vdb        unit TBs + random/directed lockstep + arch-test (dv/cov/vcs/run.py)
  flow/sim/work/cpuv-riscvdv-cov/riscvdv.vdb    riscv-dv sync campaign      (dv/cov/vcs/run_riscvdv_cov.sh)
  flow/sim/work/cpuv-legacy/vdb/*.vdb           ported legacy directed tests (dv/regress/legacy/run_all.py --cov)
  flow/sim/work/cpuv-05*/**/*.vdb               riscv-dv async-irq campaign
Usage: merge_all.py [--el FILE ...] [--out DIR] [--only GROUP ...]
"""
import argparse, glob, json, re, subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parents[3]
W = R / 'flow/sim/work'
MODS = 'rfu alu bmu idu ifu lsu csr trigger pmp mul div forward hazard bp ras cdec core'.split()
METRICS = ['line', 'cond', 'toggle', 'fsm', 'branch']
GROUPS = {
    'base': lambda: sorted(glob.glob(str(W / 'm1-coverage-03/vdb/*.vdb'))),
    'riscvdv': lambda: sorted(glob.glob(str(W / 'cpuv-riscvdv-cov/*.vdb'))),
    'legacy': lambda: sorted(glob.glob(str(W / 'cpuv-legacy/vdb/*.vdb'))),
    'irq': lambda: sorted(glob.glob(str(W / 'cpuv-05*/**/*.vdb'), recursive=True)),
}
PAT = re.compile(r'(?:\d+\.\d+\s+\d+/\d+|--\s+--)')

def cells(line):
    vals = PAT.findall(line)
    if len(vals) != 5:
        return None
    out = {}
    for k, v in zip(METRICS, vals):
        m = re.search(r'(\d+\.\d+)\s+(\d+)/(\d+)', v)
        out[k] = {'percent': float(m[1]), 'covered': int(m[2]), 'total': int(m[3])} if m else None
    return out

def parse_modlist(path):
    total, out = None, {}
    for line in path.read_text(errors='replace').splitlines():
        m = re.match(r'^\s*(?:\d+\.\d+|--)\s+.*?\s+(\w+)\s*$', line)
        c = cells(line)
        if c and total is None:
            total = c
        if m and m[1] in MODS and m[1] not in out and c:
            out[m[1]] = c
    return {'total': total, 'modules': out}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(W / 'cpuv-cov-merged'))
    ap.add_argument('--el', action='append', default=[])
    ap.add_argument('--only', action='append', choices=list(GROUPS))
    ap.add_argument('--name', default='raw')
    a = ap.parse_args()
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    groups = {g: f() for g, f in GROUPS.items() if not a.only or g in a.only}
    dirs = [d for v in groups.values() for d in v]
    if not dirs:
        sys.exit('no VDBs found')
    (out / 'dirs.txt').write_text('\n'.join(dirs) + '\n')
    rep = out / a.name
    cmd = ['urg', '-full64', '-lca', '-flex_merge', 'modules', '-hier', str(R / 'dv/cov/vcs/core.hier'),
           '-f', str(out / 'dirs.txt'), '-format', 'both', '-show', 'ratios', '-report', str(rep), '-log', str(out / f'urg-{a.name}.log')]
    for el in a.el:
        cmd += ['-elfile', el]
    # urg -f expects "-dir X" lines
    (out / 'dirs.txt').write_text(''.join(f'-dir {d}\n' for d in dirs))
    p = subprocess.run(cmd, cwd=out, capture_output=True, text=True)
    if p.returncode or not (rep / 'modlist.txt').exists():
        print(p.stdout[-3000:], p.stderr[-3000:]); sys.exit(f'urg failed rc={p.returncode}')
    res = parse_modlist(rep / 'modlist.txt')
    res['groups'] = {g: len(v) for g, v in groups.items()}
    res['elfiles'] = a.el
    res['command'] = ' '.join(cmd)
    (out / f'{a.name}.json').write_text(json.dumps(res, indent=2) + '\n')
    fmt = lambda x: '   --   ' if x is None else f"{x['percent']:6.2f}% {x['covered']}/{x['total']}"
    print('groups:', res['groups'])
    print(f"{'module':8} " + ' '.join(f'{m:>20}' for m in METRICS))
    for n in ['TOTAL'] + MODS:
        r = res['total'] if n == 'TOTAL' else res['modules'].get(n)
        if r:
            print(f'{n:8} ' + ' '.join(f'{fmt(r[m]):>20}' for m in METRICS))

if __name__ == '__main__':
    main()

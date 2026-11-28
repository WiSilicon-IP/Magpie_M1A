#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Union URG condition rows across versions; optionally apply exact row waivers."""
import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / 'flow/sim/work/cpuv-cov-merged/raw'


def read_rows(report):
    report = Path(report)
    text = (report / 'modinfo.txt' if report.is_dir() else report).read_text(errors='replace')
    rows = {}
    for m in re.finditer(r'^Cond Coverage for Module : (\w+)(?: \(version = (\d+)\))?\n(.*?)(?=^(?:Line|Cond|Toggle|FSM|Branch) Coverage for (?:Module|Instance) : |\Z)', text, re.S | re.M):
        mod, body = m[1], m[3]
        for blk in re.split(r'\n\s*\n(?=\s*LINE\s+\d+)', body):
            lm = re.search(r'LINE\s+(\d+)\s*\n\s*(?:SUB-)?EXPRESSION\s+(.+)', blk)
            hdr = re.search(r'^(-\d+-(?:\s+-\d+-)*)\s+Status\s*$', blk, re.M)
            if not lm or not hdr:
                continue
            for combo, status in re.findall(r'^\s*([01x\-](?:\s+[01x\-])*)\s+(Covered|Not Covered|Excluded)\b', blk[hdr.end():], re.M):
                if status != 'Excluded':
                    key = (mod, int(lm[1]), lm[2].strip(), ' '.join(combo.split()))
                    rows[key] = rows.get(key, False) or status == 'Covered'
    return rows


def active_waivers(path, draft=False):
    if not path:
        return []
    data = json.loads(Path(path).read_text())
    waivers = data['waivers']
    ids = [w['waiver_id'] for w in waivers]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate waiver_id')
    return [w for w in waivers if w.get('approved') is True or (draft and w.get('approved') is False)]


def condition_exclusions(rows, waivers):
    excluded = {}
    for w in waivers:
        if w.get('metric') != 'cond':
            continue
        key = (w['module'].removesuffix('.v'), w['line'], w['expression'], w['combination'])
        if key not in rows:
            raise ValueError(f"{w['waiver_id']}: condition row not found: {key}")
        if key in excluded:
            raise ValueError(f"{w['waiver_id']}: overlapping condition waiver")
        excluded[key] = w['waiver_id']
    return excluded


def summarize(rows, excluded=()):
    per = collections.defaultdict(lambda: [0, 0])
    for (mod, *_), covered in rows.items():
        if (mod, *_) in excluded:
            continue
        per[mod][1] += 1
        per[mod][0] += covered
    def metric(c, t):
        return {'covered': c, 'total': t, 'percent': round(100*c/t, 2) if t else None}
    return {'total': metric(sum(v[0] for v in per.values()), sum(v[1] for v in per.values())),
            'modules': {k: metric(*v) for k, v in sorted(per.items())}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report_dir', nargs='?', type=Path, default=DEFAULT)
    p.add_argument('--holes')
    p.add_argument('--json', type=Path)
    p.add_argument('--waivers', type=Path)
    p.add_argument('--draft', action='store_true')
    a = p.parse_args()
    if a.draft and not a.waivers:
        p.error('--draft requires --waivers')
    rows = read_rows(a.report_dir)
    excluded = condition_exclusions(rows, active_waivers(a.waivers, a.draft))
    raw = summarize(rows)
    adjusted = summarize(rows, excluded)
    out = dict(raw)
    if a.waivers:
        out['adjusted'] = adjusted
        out['waived'] = [{'module': k[0], 'line': k[1], 'expression': k[2], 'combination': k[3], 'covered': rows[k], 'waiver_id': v} for k, v in sorted(excluded.items())]
    for label, data in [('raw', raw)] + ([('DRAFT adjusted' if a.draft else 'approved adjusted', adjusted)] if a.waivers else []):
        t = data['total']
        print(f"cond (version-union, {label}): {t['percent']}% {t['covered']}/{t['total']}")
        for mod, v in data['modules'].items():
            pct = f"{v['percent']:.2f}%" if v['percent'] is not None else '--'
            print(f"  {mod:8} {pct:>7} {v['covered']}/{v['total']}")
    for k, wid in sorted(excluded.items()):
        print(f'  WAIVED {wid}: {k} covered={rows[k]}')
    if a.holes:
        holes = collections.defaultdict(list)
        for (mod, line, expr, combo), covered in rows.items():
            if mod == a.holes and not covered and (mod, line, expr, combo) not in excluded:
                holes[(line, expr)].append(combo)
        for (line, expr), combos in sorted(holes.items()):
            print(f'  {a.holes}:{line}  {expr[:100]}  missing {combos}')
    if a.json:
        a.json.write_text(json.dumps(out, indent=2) + '\n')


if __name__ == '__main__':
    main()

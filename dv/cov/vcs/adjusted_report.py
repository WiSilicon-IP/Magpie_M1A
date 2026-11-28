#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Report URG module metrics and exact, auditable reporting-layer exclusions.

Waiver selectors: line: line; branch: line and combination; cond: line,
expression and combination; toggle: signal_re, bit_lo, bit_hi, direction
('0->1' or '1->0'). Selectors match only module-definition coverage.
"""
import argparse
import json
import re
from pathlib import Path
import cond_union


def sections(text, kind):
    pat = rf'^{kind} Coverage for Module : (\w+)\n(.*?)(?=^(?:Line|Cond|Toggle|FSM|Branch) Coverage for (?:Module|Instance) : |^Module : |\Z)'
    return {m[1]: m[2] for m in re.finditer(pat, text, re.M | re.S)}


def module_metrics(text):
    result = {}
    pat = r'^Module : (\w+)\n=+\nSCORE\s+LINE\s+COND\s+TOGGLE\s+FSM\s+BRANCH\s*\n([^\n]+)'
    for m in re.finditer(pat, text, re.M):
        cells = re.findall(r'(?:\d+\.\d+\s+\d+/\d+|--\s+--)', m[2])
        if len(cells) != 5:
            raise ValueError(f'cannot parse module summary for {m[1]}')
        result[m[1]] = {}
        for metric, cell in zip(('line', 'cond', 'toggle', 'fsm', 'branch'), cells):
            ratio = re.search(r'(\d+)/(\d+)', cell)
            if ratio:
                result[m[1]][metric] = list(map(int, ratio.groups()))
    if not result:
        raise ValueError('no module summaries found')
    return result


def parse_points(text):
    points = {}
    for mod, body in sections(text, 'Line').items():
        for line, covered, total in re.findall(r'^\s*(\d+)\s+(\d+)/(\d+)\s+', body, re.M):
            key = ('line', mod, int(line))
            if key in points:
                raise ValueError(f'duplicate line {key}')
            points[key] = (int(covered), int(total))
    for mod, body in sections(text, 'Branch').items():
        # A table belongs to the immediately preceding top-level source line.
        for block in re.split(r'\n\s*\n(?=\d+\s)', body):
            lm = re.match(r'\s*(\d+)\s+', block)
            table = re.search(r'\nBranches:\s*\n\s*-(?:\d+)-(?:\s+-\d+-)*\s+Status\s*\n(.*)', block, re.S)
            if not lm or not table:
                continue
            for combo, status in re.findall(r'^[ \t]*(\S+(?:[ \t]+\S+)*?)[ \t]+(Covered|Not Covered|Excluded)\b', table[1], re.M):
                if status == 'Excluded':
                    continue
                key = ('branch', mod, int(lm[1]), ' '.join(combo.split()))
                if key in points:
                    raise ValueError(f'duplicate branch {key}')
                points[key] = (int(status == 'Covered'), 1)
    for mod, body in sections(text, 'Toggle').items():
        for name, rng, _, t10, t01 in re.findall(r'^(\S+?)(\[\d+(?::\d+)?\])?\s+(Yes|No)\s+(Yes|No)\s+(Yes|No)\b', body, re.M):
            nums = list(map(int, re.findall(r'\d+', rng)))
            bits = range(min(nums), max(nums)+1) if nums else [None]
            for bit in bits:
                for direction, status in (('1->0', t10), ('0->1', t01)):
                    key = ('toggle', mod, name, bit, direction)
                    if key in points:
                        raise ValueError(f'duplicate toggle {key}')
                    points[key] = (int(status == 'Yes'), 1)
    return points


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report_dir', type=Path)
    p.add_argument('waivers', type=Path)
    p.add_argument('--draft', action='store_true')
    p.add_argument('--json', type=Path)
    a = p.parse_args()
    report_file = a.report_dir / 'modinfo.txt' if a.report_dir.is_dir() else a.report_dir
    text = report_file.read_text(errors='replace')
    raw = module_metrics(text)
    rows = cond_union.read_rows(a.report_dir)
    cs = cond_union.summarize(rows)
    for mod, v in cs['modules'].items():
        raw[mod]['cond'] = [v['covered'], v['total']]
    adj = {m: {k: v[:] for k, v in vals.items()} for m, vals in raw.items()}
    points = parse_points(text)
    for mod, values in raw.items():
        for metric in ('line', 'branch', 'toggle'):
            if metric not in values:
                continue
            found = [v for k, v in points.items() if k[:2] == (metric, mod)]
            counts = [sum(v[i] for v in found) for i in (0, 1)]
            if counts != values[metric]:
                raise ValueError(f'{mod} {metric}: parsed {counts} differs from URG {values[metric]}')
    waivers = cond_union.active_waivers(a.waivers, a.draft)
    cex = cond_union.condition_exclusions(rows, waivers)
    removed = []
    seen = set()
    for w in waivers:
        metric, mod = w['metric'], w['module'].removesuffix('.v')
        if metric == 'cond':
            keys = [('cond',) + k for k, wid in cex.items() if wid == w['waiver_id']]
        elif metric == 'line':
            keys = [('line', mod, w['line'])]
        elif metric == 'branch':
            keys = [('branch', mod, w['line'], w['combination'])]
        elif metric == 'toggle':
            pat = re.compile(w['signal_re'])
            keys = [k for k in points if k[0] == 'toggle' and k[1] == mod and pat.fullmatch(k[2]) and k[3] is not None and w['bit_lo'] <= k[3] <= w['bit_hi'] and k[4] == w['direction']]
        else:
            raise ValueError(f"{w['waiver_id']}: unsupported metric {metric}")
        if not keys:
            raise ValueError(f"{w['waiver_id']}: selector matched no rows")
        for key in keys:
            if key in seen:
                raise ValueError(f'overlapping waiver: {key}')
            seen.add(key)
            if metric == 'cond':
                covered, total = int(rows[key[1:]]), 1
            else:
                if key not in points:
                    raise ValueError(f"{w['waiver_id']}: coverage point not found: {key}")
                covered, total = points[key]
            adj[mod][metric][0] -= covered
            adj[mod][metric][1] -= total
            removed.append({'waiver_id': w['waiver_id'], 'point': key, 'covered': covered, 'total': total})
    metrics = ('line', 'branch', 'cond', 'toggle')
    def fmt(pair):
        c, t = pair
        return f'{100*c/t:.2f}% {c}/{t}' if t else f'-- {c}/{t}'
    print('Condition uses version union; other metrics use URG module-definition totals.')
    print('Adjustment:', 'DRAFT (includes unapproved)' if a.draft else 'approved only')
    for mod in sorted(raw):
        print(mod)
        for metric in metrics:
            if metric in raw[mod]:
                print(f'  {metric:7} raw {fmt(raw[mod][metric]):20} adjusted {fmt(adj[mod][metric])}')
    print('TOTAL')
    totals = {}
    for metric in metrics:
        r = [sum(v.get(metric, [0, 0])[i] for v in raw.values()) for i in (0, 1)]
        d = [sum(v.get(metric, [0, 0])[i] for v in adj.values()) for i in (0, 1)]
        totals[metric] = {'raw': r, 'adjusted': d}
        print(f'  {metric:7} raw {fmt(r):20} adjusted {fmt(d)}')
    for item in removed:
        print('WAIVED', json.dumps(item, ensure_ascii=False))
    if a.json:
        a.json.write_text(json.dumps({'draft': a.draft, 'modules': {m: {'raw': raw[m], 'adjusted': adj[m]} for m in raw}, 'totals': totals, 'waived': removed}, indent=2) + '\n')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Print selected signals of an SBY counterexample VCD, one row per clock step.

usage: vcd_steps.py trace.vcd sig_regex [sig_regex ...]
Signals are matched (re.search) against the full dotted hierarchical name; values in hex.
"""
import re
import sys


def parse(path):
    ids, scope, vals, times = {}, [], {}, []
    cur = None
    with open(path) as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            if t[0] == '$scope':
                scope.append(t[2])
            elif t[0] == '$upscope':
                scope.pop()
            elif t[0] == '$var':
                name = '.'.join(scope + [t[4]])
                ids.setdefault(t[3], []).append((name, int(t[2])))
            elif t[0].startswith('#'):
                cur = int(t[0][1:])
                times.append(cur)
            elif cur is not None:
                if t[0][0] in 'bB':
                    v, i = t[0][1:], t[1]
                elif t[0][0] in '01xz':
                    v, i = t[0][0], t[0][1:]
                else:
                    continue
                vals.setdefault(i, []).append((cur, v))
    return ids, vals, times


def main():
    ids, vals, times = parse(sys.argv[1])
    pats = [re.compile(p) for p in sys.argv[2:]]
    sel = []
    for i, names in ids.items():
        for n, w in names:
            if any(p.search(n) for p in pats):
                sel.append((n, i, w))
                break
    sel.sort()
    clk_times = sorted(set(times))
    # SBY VCDs toggle the clock every 5 units; sample at each rising-edge time (multiples of 10)
    samples = [t for t in clk_times if t % 10 == 0] or clk_times
    for n, i, w in sel:
        hist = vals.get(i, [])
        row = []
        for s in samples:
            v = None
            for (tt, vv) in hist:
                if tt <= s:
                    v = vv
                else:
                    break
            if v is None:
                row.append('-')
            elif all(c in '01' for c in v):
                row.append(format(int(v, 2), 'x'))
            else:
                row.append(v)
        print(f'{n[-48:]:>48} ' + ' '.join(f'{x:>8}' for x in row))


if __name__ == '__main__':
    main()

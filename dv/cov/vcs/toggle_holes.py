#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""List untoggled transitions per module/signal from a urg text report (modinfo.txt).
Usage: toggle_holes.py [report_dir] [--json out.json] [--top N]"""
import json, re, sys, collections
from pathlib import Path

R = Path(__file__).resolve().parents[3]
args = [a for a in sys.argv[1:] if not a.startswith('--')]
rep = Path(args[0]) if args else R / 'flow/sim/work/cpuv-cov-merged/raw'
top = int(sys.argv[sys.argv.index('--top') + 1]) if '--top' in sys.argv else 25
text = (rep / 'modinfo.txt').read_text(errors='replace')
out = {}
for m in re.finditer(r'Toggle Coverage for Module : (\w+)\n(.*?)(?=\n(?:Line|Condition|Toggle|FSM|Branch) Coverage for |\Z)', text, re.S):
    mod, body = m[1], m[2]
    sigs = collections.Counter()
    for name, rng, t, t10, t01 in re.findall(r'^(\S+?)(\[\d+(?::\d+)?\])?\s+(Yes|No)\s+(Yes|No)\s+(Yes|No)\b', body, re.M):
        if t == 'Yes':
            continue
        width = 1
        if rng:
            nums = list(map(int, re.findall(r'\d+', rng)))
            width = abs(nums[0] - nums[-1]) + 1
        sigs[name] += width * ((t10 == 'No') + (t01 == 'No'))
    if sigs:
        out[mod] = dict(sigs.most_common())
total = {k: sum(v.values()) for k, v in out.items()}
for mod in sorted(out, key=lambda k: -total[k]):
    print(f'== {mod}: {total[mod]} untoggled transitions')
    for s, n in list(out[mod].items())[:top]:
        print(f'   {n:5d}  {s}')
if '--json' in sys.argv:
    Path(sys.argv[sys.argv.index('--json') + 1]).write_text(json.dumps(out, indent=1))

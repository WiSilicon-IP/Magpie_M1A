#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Translate explicitly selected waivers against URG -dump full_exclusions templates.

Example: el_from_waivers.py waivers.json --templates DIR --out draft.el --draft
Templates must be generated from the same VDBs and module merge as the report.
No implicit scope expansion, and unmatched waivers are an error.
"""
import argparse
import json
import re
import sys
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('waivers', type=Path)
    p.add_argument('--templates', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--draft', action='store_true')
    p.add_argument('--allow-unsafe-version-merge', action='store_true',
                   help='experimental only: URG may apply versioned condition exclusions to the wrong version')
    a = p.parse_args()
    entries = json.loads(a.waivers.read_text())['waivers']
    chosen = [w for w in entries if w.get('approved') is True or a.draft]
    result = []
    counts = {w['waiver_id']: 0 for w in chosen}
    for metric, ext in [('toggle', 'tgl'), ('line', 'line'), ('cond', 'cond')]:
        selected = [w for w in chosen if w.get('metric') == metric]
        if not selected:
            continue
        template = a.templates / ('fullexclude_module.' + ext)
        data = template.read_text()
        if metric == 'cond' and not a.allow_unsafe_version_merge:
            for w in selected:
                modname = re.escape(w['module'].removesuffix('.v'))
                versions = re.findall(r'^// MODULE: ' + modname + r' \(version = (\d+)\)$', data, re.M)
                if len(set(versions)) > 1:
                    sys.exit('Refusing versioned condition exclusions for ' + w['module'] +
                             ': URG may apply vectors to the wrong version; use a version-isolated VDB or --allow-unsafe-version-merge for experiments only')
        for section in re.split(r'(?=^// CHECKSUM: )', data, flags=re.M)[1:]:
            checksum = re.search(r'^// CHECKSUM: (.+)$', section, re.M)
            module = re.search(r'^// MODULE: (\S+)', section, re.M)
            annotation = re.search(r'^// ANNOTATION: "ModuleName: (.+)"$', section, re.M)
            if not (checksum and module and annotation):
                continue
            mod = module.group(1).split('(')[0].strip()
            relevant = [w for w in selected if w['module'].removesuffix('.v') == mod]
            if not relevant:
                continue
            emitted = []
            line_no = None
            for line in section.splitlines():
                loc = re.search(r'LineNumber: (\d+)', line)
                if loc:
                    line_no = int(loc.group(1))
                obj = line.removeprefix('// ')
                for w in relevant:
                    out = None
                    if metric == 'toggle':
                        m = re.fullmatch(r'Toggle (\S+) "(\w+) ([^"]+)"', obj)
                        if m and re.fullmatch(w['signal_re'], m[1]):
                            width = re.search(r'\[(\d+):(\d+)\]$', m[3])
                            lo, hi = w['bit_lo'], w['bit_hi']
                            if width and int(width[2]) <= lo <= hi <= int(width[1]):
                                sel = str(lo) if lo == hi else f'{hi}:{lo}'
                                out = f'Toggle {m[1]} [{sel}] "{m[2]} {m[3]}"'
                            elif not width and lo == hi == 0:
                                out = obj
                    elif metric == 'line':
                        if line_no == w['template_line'] and obj.startswith('Block ') and w['signature'] in obj:
                            out = obj
                    elif metric == 'cond':
                        if line_no == w['template_line'] and obj.startswith('Condition ') and w['expression'] in obj:
                            v = re.search(r'\(\d+ "([01-]+)"\)$', obj)
                            if v and v[1] in w['vectors']:
                                out = obj
                    if out:
                        emitted.append(out)
                        counts[w['waiver_id']] += 1
            if emitted:
                result += [f'CHECKSUM: {checksum[1]}', f'ANNOTATION: "ModuleName: {annotation[1]}"',
                           f'MODULE: {module[1]}', *sorted(set(emitted)), '']
    missing = [k for k, v in counts.items() if not v]
    if missing:
        sys.exit('Unmatched waivers (no output written): ' + ', '.join(missing))
    a.out.write_text('\n'.join(result) + '\n')
    print(json.dumps({'translated': counts, 'draft': a.draft, 'output': str(a.out)}, indent=2))


if __name__ == '__main__':
    main()

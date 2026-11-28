#!/usr/bin/python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
"""Re-key condition waivers / line exclusions to the line numbers of a new RTL revision.

A waiver keeps its proof; only its line key moves. Old->new line mapping is computed exactly with difflib from
the RTL file the waiver was written against (OLD_RTL_DIR) and the current rtl/ (lines that changed are not
mapped and the waiver is dropped for re-review). After mapping, a condition waiver must still match an uncovered
row (same module, line, expression, combination); waivers whose row is now covered or gone are dropped and listed.
Usage: remap_waivers.py REPORT_DIR OLD_RTL_DIR COND_IN COND_OUT [--lines LINE_IN LINE_OUT]
"""
import difflib, json, re, sys
from pathlib import Path

R = Path(__file__).resolve().parents[3]

def line_map(old, new):
    a, b = old.read_text().splitlines(), new.read_text().splitlines()
    m = {}
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for i in range(blk.size):
            m[blk.a + i + 1] = blk.b + i + 1
    return m

def cond_rows(report):
    text = (Path(report) / 'modinfo.txt').read_text(errors='replace')
    rows = {}
    for m in re.finditer(r'^Cond Coverage for Module : (\w+)(?: \(version = (\d+)\))?\n(.*?)(?=^(?:Line|Cond|Toggle|FSM|Branch) Coverage for Module : |\Z)', text, re.S | re.M):
        for blk in re.split(r'\n\s*\n(?=\s*LINE\s+\d+)', m[3]):
            lm = re.search(r'LINE\s+(\d+)\s*\n\s*(?:SUB-)?EXPRESSION\s+(.+)', blk)
            hdr = re.search(r'^(-\d+-(?:\s+-\d+-)*)\s+Status\s*$', blk, re.M) if lm else None
            if not hdr: continue
            for r in re.findall(r'^\s*([01x\-](?:\s+[01x\-])*)\s+(Covered|Not Covered|Excluded)\b', blk[hdr.end():], re.M):
                key = (m[1], int(lm[1]), lm[2].strip(), ' '.join(r[0].split()))
                rows[key] = rows.get(key, False) or r[1] == 'Covered'
    return rows

def line_holes(report):
    s = (Path(report) / 'modinfo.txt').read_text(errors='replace')
    out = {}
    for m in re.finditer(r'Line Coverage for Module : (\w+)\n(.*?)(?=\n(?:Line|Cond|Toggle|FSM|Branch) Coverage for Module : |\Z)', s, re.S):
        for no, code in re.findall(r'^\s*(\d+)\s+0/\d+\s+==>\s+(.+)$', m[2], re.M):
            out[(m[1], int(no))] = code.strip()
    return out

def main():
    rep, old_dir, cin, cout = sys.argv[1:5]
    maps = {}
    def mp(mod, line):
        if mod not in maps:
            maps[mod] = line_map(Path(old_dir) / f'{mod}.v', R / 'rtl' / f'{mod}.v')
        return maps[mod].get(int(line))
    rows = cond_rows(rep)
    data = json.loads(Path(cin).read_text())
    kept, dropped, moved = [], [], 0
    for w in data['waivers']:
        mod = str(w['module']).replace('.v', '')
        nl = mp(mod, w['line'])
        if nl is None:
            dropped.append((w['waiver_id'], f'line {w["line"]} changed in RTL — re-review')); continue
        key = (mod, nl, w.get('expression'), w.get('combination'))
        if key not in rows:
            dropped.append((w['waiver_id'], f'row gone at {mod}:{nl}')); continue
        if rows[key]:
            dropped.append((w['waiver_id'], f'now covered at {mod}:{nl}')); continue
        if nl != int(w['line']):
            w = dict(w, line_previous=w.get('line_previous', w['line']), line=nl); moved += 1
        kept.append(w)
    data['waivers'] = kept
    Path(cout).write_text(json.dumps(data, indent=1))
    print(f'cond: kept {len(kept)} (re-keyed {moved}), dropped {len(dropped)}')
    for d in dropped: print('  dropped', *d)
    if '--lines' in sys.argv:
        i = sys.argv.index('--lines'); lin, lout = sys.argv[i + 1], sys.argv[i + 2]
        holes = line_holes(rep)
        out = []
        for x in json.loads(Path(lin).read_text()):
            mod = str(x['module']).replace('.v', '')
            nl = mp(mod, x['line'])
            if nl is None or (mod, nl) not in holes:
                print('  line exclusion dropped', mod, x['line'], '->', nl); continue
            out.append(dict(x, line_previous=x.get('line_previous', x['line']), line=nl, source_text=holes[(mod, nl)]))
        Path(lout).write_text(json.dumps(out, indent=1))
        left = sorted(set(holes) - {(str(x['module']).replace('.v', ''), x['line']) for x in out})
        print(f'lines: {len(out)} exclusions re-keyed; uncovered lines without exclusion: {left}')

if __name__ == '__main__':
    main()

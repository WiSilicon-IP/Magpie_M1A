#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Report required unit collateral without blocking an export."""
import argparse
import html
import json
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / 'release/layout.json'
def lane(unit):
    if unit.startswith('ip/bus/'): return 'bus'
    if any(unit.startswith('ip/periph/apb_'+n) for n in ('spi','i2c','can')): return 'periph-b'
    if unit.startswith('ip/'): return 'periph-a'
    return 'cpuv/integration'

def matrix(root, config):
    units = []
    for pat in config['unit_roots']:
        units.extend(sorted(root.glob(pat)) if '*' in pat else [root / pat])
    rows = []
    for unit in units:
        if not unit.is_dir(): continue
        rel = unit.relative_to(root).as_posix() or '.'; name = 'cpu_m1' if rel == '.' else unit.name
        for item, spec in config['items'].items():
            if item in config.get('not_applicable', {}).get(rel, []): status, evidence = 'n/a', ''
            else:
                pats = spec['patterns'] + config.get('special_patterns', {}).get(rel, {}).get(item, [])
                def usable(p):
                    return not spec.get('portable') or '$MAGPIE_HOME' in p.read_text(errors='replace') or '${MAGPIE_HOME}' in p.read_text(errors='replace')
                # "@path" = relative to the package root (shared runners / waivers used by several IPs)
                found = sorted(set(p.relative_to(root).as_posix() for pat in pats for p in (root if pat.startswith(('docs/html/', '@')) else unit).glob(pat.lstrip('@')) if p.is_file() and usable(p)))
                gen = spec.get('generated', '').format(name=name)
                if gen and (root / gen).is_file() and usable(root / gen): found.append(gen + ' (generated synthesis collateral)')
                status, evidence = ('present', ', '.join(found)) if found else ('missing', '')
            rows.append(dict(unit=rel, item=item, status=status, evidence=evidence, owner=lane(rel)))
    return rows

def main():
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument('tree'); ap.add_argument('--json'); ap.add_argument('--html'); a = ap.parse_args()
    config = json.loads(CONFIG.read_text())
    rows = matrix(Path(a.tree).resolve(), config)
    # A missing item fails unless it is an accepted gap: release/layout.json "accepted_gaps" lists
    # {"unit", "item", "reason", "owner"}; each entry must give a reason. Accepted gaps that are now
    # present are reported so the list can be pruned.
    accepted = {(g['unit'], g['item']): g for g in config.get('accepted_gaps', [])}
    for g in accepted.values():
        if len(str(g.get('reason', '')).strip()) < 10: raise SystemExit('accepted gap without a reason: %s %s' % (g['unit'], g['item']))
    for r in rows:
        if r['status'] == 'missing' and (r['unit'], r['item']) in accepted:
            r['status'] = 'accepted gap'; r['evidence'] = accepted[(r['unit'], r['item'])]['reason']
    present_now = sorted('%s %s' % k for k in accepted if any(r['unit'] == k[0] and r['item'] == k[1] and r['status'] == 'present' for r in rows))
    if a.json:
        p=Path(a.json); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(rows, indent=2)+'\n')
    if a.html:
        p=Path(a.html); p.parent.mkdir(parents=True, exist_ok=True)
        cols=('unit','item','status','evidence','owner')
        p.write_text('<!doctype html>\n<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary\n Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->\n<meta charset="utf-8"><title>Delivery layout</title><style>body{font-family:sans-serif}table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:.3em}</style><h1>Delivery layout</h1><p>Generated synthesis collateral is accepted where shown.</p><table><tr>'+''.join('<th>'+x+'</th>' for x in cols)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(r[x]))+'</td>' for x in cols)+'</tr>' for r in rows)+'</table>')
    for r in rows:
        if r['status']=='missing': print('FAIL {owner}: {unit}: {item} missing'.format(**r))
    for k in present_now: print('NOTE accepted gap now present, prune it from release/layout.json: ' + k)
    missing = sum(r['status']=='missing' for r in rows); gaps = sum(r['status']=='accepted gap' for r in rows)
    print('Layout: {} items, {} missing, {} accepted gaps'.format(len(rows), missing, gaps))
    return 1 if missing else 0
if __name__ == '__main__': raise SystemExit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Delivery sign-off gate: Formality + SpyGlass + SBY (Hans, 2026-11-26).

  python3 tools/check_signoff.py [tree]                 check: every criterion in
        release/signoff.json has a PASS result recorded for the RTL now in <tree>
        (results live in release/signoff/<criterion>.json, one file per criterion, so
        lanes recording different criteria never touch the same file; results still
        present in release/signoff.json are read too, for older revisions)
  python3 tools/check_signoff.py --fingerprint [tree]   print the RTL fingerprint
  python3 tools/check_signoff.py --record ID --status PASS|FAIL --evidence PATH \
        [--summary TEXT] [--owner LANE] [--tool-version TEXT]
        record a result (run in the repo whose RTL was checked; evidence must be a
        committed file, normally an HTML report under docs/html/)

The RTL fingerprint is a SHA-256 over every RTL source (rtl/, soc/rtl/, ip/*/*/rtl/:
.v .sv .vh .svh .f), so a result only counts for exactly the RTL it was run on: any RTL
change makes all three results stale and the export fails until they are re-run.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RTL_GLOBS = ['rtl/**/*', 'soc/rtl/**/*', 'ip/*/*/rtl/**/*']
RTL_EXT = {'.v', '.sv', '.vh', '.svh', '.f'}


def fingerprint(tree):
    files = sorted({p for g in RTL_GLOBS for p in tree.glob(g) if p.is_file() and p.suffix in RTL_EXT})
    h = hashlib.sha256()
    for p in files:
        h.update(p.relative_to(tree).as_posix().encode() + b'\0' + p.read_bytes() + b'\0')
    return h.hexdigest(), len(files)


def load(tree):
    """Return (criteria_path, data) with data['results'] = legacy results + per-criterion files."""
    if os.environ.get('SIGNOFF_JSON'):        # export passes the combined record committed at the exported rev
        p = Path(os.environ['SIGNOFF_JSON'])
        return p, json.loads(p.read_text(encoding='utf-8'))
    p = tree / 'release/signoff.json'
    if not p.is_file():
        p = ROOT / 'release/signoff.json'      # exported trees do not carry release/
    data = json.loads(p.read_text(encoding='utf-8'))
    res = list(data.get('results', []))
    d = p.parent / 'signoff'
    for c in data['criteria']:
        f = d / (c['id'] + '.json')
        if f.is_file():
            res += json.loads(f.read_text(encoding='utf-8')).get('results', [])
    data['results'] = res
    return p, data


def combined_at_rev(git_show, rev):
    """Combined criteria+results JSON text for an exported revision (git_show(spec) -> bytes)."""
    data = json.loads(git_show(rev + ':release/signoff.json').decode('utf-8'))
    res = list(data.get('results', []))
    for c in data['criteria']:
        try:
            res += json.loads(git_show('%s:release/signoff/%s.json' % (rev, c['id'])).decode('utf-8')).get('results', [])
        except Exception:
            pass
    data['results'] = res
    return json.dumps(data, indent=2, ensure_ascii=False)


def check(tree):
    fp, n = fingerprint(tree)
    _, data = load(tree)
    rows, bad = [], 0
    for c in data['criteria']:
        res = [r for r in data.get('results', []) if r['id'] == c['id']]
        cur = [r for r in res if r.get('rtl_fingerprint') == fp]
        if not res:
            v, why = 'FAIL', 'no result recorded'
        elif not cur:
            v, why = 'FAIL', 'stale: last result is for different RTL (%s, %s)' % (res[-1].get('date'), res[-1].get('rtl_fingerprint', '')[:12])
        elif cur[-1]['status'] != 'PASS':
            v, why = 'FAIL', 'status %s: %s' % (cur[-1]['status'], cur[-1].get('summary', ''))
        elif not (tree / cur[-1]['evidence']).is_file() and not (ROOT / cur[-1]['evidence']).is_file():
            v, why = 'FAIL', 'evidence file missing: ' + cur[-1]['evidence']
        else:
            v, why = 'PASS', '%s (%s, %s)' % (cur[-1].get('summary', ''), cur[-1]['evidence'], cur[-1].get('date'))
        bad += v == 'FAIL'
        rows.append((v, c['id'], why))
        print('%s signoff %s: %s' % (v, c['id'], why))
    print('Sign-off (Formality + SpyGlass + SBY): RTL %s over %d files, %d/%d criteria PASS'
          % (fp[:12], n, len(rows) - bad, len(rows)))
    return 1 if bad else 0


def record(a):
    fp, n = fingerprint(ROOT)
    path, data = load(ROOT)
    ids = [c['id'] for c in data['criteria']]
    if a.record not in ids:
        sys.exit('unknown criterion %r (one of %s)' % (a.record, ids))
    if not (ROOT / a.evidence).is_file():
        sys.exit('evidence file not found: ' + a.evidence)
    f = path.parent / 'signoff' / (a.record + '.json')
    f.parent.mkdir(exist_ok=True)
    rec = json.loads(f.read_text(encoding='utf-8')) if f.is_file() else {'criterion': a.record, 'results': []}
    rec['results'].append(dict(
        id=a.record, status=a.status, rtl_fingerprint=fp, rtl_files=n, evidence=a.evidence,
        summary=a.summary or '', owner=a.owner or '', tool_version=a.tool_version or '',
        date=datetime.date.today().isoformat()))
    f.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('recorded %s %s for RTL %s in %s' % (a.record, a.status, fp[:12], f.relative_to(ROOT)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tree', nargs='?', default=str(ROOT))
    ap.add_argument('--fingerprint', action='store_true')
    ap.add_argument('--record'); ap.add_argument('--status', choices=['PASS', 'FAIL'])
    ap.add_argument('--evidence'); ap.add_argument('--summary'); ap.add_argument('--owner'); ap.add_argument('--tool-version')
    a = ap.parse_args()
    if a.record:
        if not (a.status and a.evidence):
            ap.error('--record needs --status and --evidence')
        return record(a)
    tree = Path(a.tree).resolve()
    if a.fingerprint:
        fp, n = fingerprint(tree); print(fp, n); return 0
    return check(tree)


if __name__ == '__main__':
    sys.exit(main())

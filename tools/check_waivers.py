#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Audit waiver records and emit a customer-readable register."""
import argparse
import html
import json
import re
from pathlib import Path

SKIP = {'.git', 'build', 'work', 'csrc'}
def owner(path):
    p = str(path)
    if p.startswith('ip/bus/'): return 'bus'
    if any(p.startswith('ip/periph/apb_' + n) for n in ('spi', 'i2c', 'can')): return 'periph-b'
    if p.startswith(('ip/periph/', 'ip/sys/', 'ip/common/')): return 'periph-a'
    return 'cpuv/integration'

_JW = {}
def json_waivers(root):
    """Toggle/line waivers from dv/cpu/cov/waivers/*.json as matchers: module (file stem) + signal regex/list."""
    if root in _JW: return _JW[root]
    out = []
    for f in sorted((root / 'dv/cpu/cov/waivers').glob('*.json')):
        try: data = json.loads(f.read_text(encoding='utf-8'))
        except ValueError: continue
        if isinstance(data, list): data = {'waivers': data}   # bare-list waiver files
        if not isinstance(data, dict): continue
        fa = data.get('approver_dv_lead') or ''
        for w in data.get('waivers', []):
            if not isinstance(w, dict): continue
            mod = re.sub(r'\.s?v$', '', str(w.get('module', '')))
            mod = '' if '*' in mod else mod
            if w.get('signal_re'):
                rx = re.compile(w['signal_re'])   # applied to "name[bits]" (signal_re usually anchors with ^name\[)
                match = (lambda rx: lambda sig: bool(rx.search(sig)) or bool(rx.search(sig.split('[')[0])))(rx)
            elif w.get('signals'):
                names = set(str(x) for x in w['signals'])
                match = (lambda names: lambda sig: sig in names)(names)
            else:
                continue
            out.append(dict(id=w.get('waiver_id') or w.get('id', ''), module=mod, match=match,
                            reason=w.get('structural_basis') or w.get('reason', ''),
                            owner=w.get('approver') or data.get('approver') or fa,
                            approved=w.get('approved') is True or (w.get('approved') is None and bool(fa))))
    _JW[root] = out
    return out

def audit(root):
    rows = []
    def add(path, line, rule, scope, reason, reviewer, extra=''):
        reason = str(reason or '').strip()
        problems = []
        if len(reason) < 20 or re.search(r'\b(?:TBD|TODO)\b|^(?:ok|waived|n/?a)[.! ]*$', reason, re.I): problems.append('invalid reason')
        if extra: problems.append(extra)
        warnings = []
        if not reviewer: warnings.append('no owner/reviewer')
        if '-file_line' in scope and not re.search(r'-(?:msg|regexp)\b', scope): warnings.append('line-number-only scope')
        verdict = 'FAIL' if problems else ('WARN' if warnings else 'PASS')
        rows.append(dict(file=str(path), line=line, rule=str(rule), scope=str(scope), reason=reason, owner=str(reviewer or ''), lane=owner(path), verdict=verdict, details='; '.join(problems + warnings)))
    for f in sorted(root.rglob('*')):
        if not f.is_file() or any(x in SKIP for x in f.relative_to(root).parts): continue
        if f.relative_to(root).parts[:1] == ('flow',) and f.relative_to(root).parts[:2] != ('flow', 'lint'): continue
        p = f.relative_to(root)
        try: s = f.read_text(encoding='utf-8')
        except (UnicodeError, OSError): continue
        header = '\n'.join(s.splitlines()[:15])
        reviewer = re.search(r'(?:reviewed\s+\d{4}-\d\d-\d\d|(?:owner|reviewer)\s*:\s*[^\n]+)', header, re.I)
        reviewer = reviewer.group(0).strip() if reviewer else ''
        if f.suffix == '.awl':
            for m in re.finditer(r'(?m)^[ \t]*waive\s+(?:[^\n]*\\\n)*[^\n]*', s):
                body = re.sub(r'\\[ \t]*\n', ' ', m.group(0))
                def opt(key):
                    v = re.search(r'-(?:' + key + r')\s+(?:\{([^}]*)\}|"([^"]*)"|([^\s]+))', body)
                    return next((x for x in v.groups() if x is not None), '') if v else ''
                add(p, s.count('\n', 0, m.start()) + 1, opt('rules?'), body, opt('comment'), reviewer)
        elif p.parts[:3] == ('dv', 'cov', 'waivers') and f.suffix == '.json':
            try: data = json.loads(s)
            except ValueError as e:
                add(p, 1, 'JSON', '', '', '', 'invalid JSON: ' + str(e)); continue
            # Accept a bare list of waivers as well as {"waivers": [...]}. Unapproved drafts live in
            # dv/cpu/cov/waivers_draft/ (not scanned: only dv/cpu/cov/waivers/ is the approved set).
            if isinstance(data, list): data = {'waivers': data}
            if not isinstance(data, dict):
                add(p, 1, 'JSON', '', '', '', 'unsupported JSON layout'); continue
            # approval may be per waiver (approved: true) or recorded once per file (approver_dv_lead)
            file_approver = data.get('approver_dv_lead') or ''
            for w in data.get('waivers', []):
                if not isinstance(w, dict):
                    add(p, 1, 'JSON', '', '', '', 'invalid waiver'); continue
                ident = w.get('waiver_id') or w.get('id', '')
                line = next((i for i, l in enumerate(s.splitlines(), 1) if ident and ident in l), 1)
                approved = w.get('approved') is True or (w.get('approved') is None and bool(file_approver))
                add(p, line, ident, w.get('module', '') + ' ' + str(w.get('signal_re', w.get('signals', ''))), w.get('structural_basis', w.get('reason', '')), w.get('owner') or w.get('reviewer') or w.get('approver') or data.get('reviewer') or data.get('approver') or file_approver or data.get('producer'), '' if approved else 'not approved')
        elif f.suffix in ('.v', '.sv', '.vh', '.svh'):
            for i, line in enumerate(s.splitlines(), 1):
                m = re.search(r'(?:spyglass\s+disable|lint_off|coverage_off)\b([^*\n]*)', line, re.I)
                if m:
                    tail = line[m.start():]
                    rest = tail.split('*/', 1)[1].strip(' /\t') if '*/' in tail else ''
                    add(p, i, m.group(0).strip(), line.strip(), rest, reviewer)
        elif f.suffix.lower() in ('.el', '.vrefine'):
            # URG exclusion files are generated from dv/cpu/cov/waivers/*.json (dv/cpu/cov/vcs/el_from_waivers.py):
            # each entry must trace to an approved source waiver, whose reason is reported here.
            src = json_waivers(root)
            module = ''
            for i, line in enumerate(s.splitlines(), 1):
                a = re.search(r'ModuleName:\s*(\w+)', line)
                if a: module = a.group(1)
                m = re.match(r'\s*(Toggle|Line|Cond|Branch|FSM)\s+(\S+)(?:\s+(\[[^\]]*\]))?', line, re.I)
                if not m: continue
                sig = m.group(2) + (m.group(3) or '')
                hit = next((w for w in src if w['module'] in (module, '') and w['match'](sig)), None)
                if hit:
                    add(p, i, 'coverage exclusion', line.strip(), hit['reason'], hit['owner'] or reviewer,
                        '' if hit['approved'] else 'source waiver %s not approved' % hit['id'])
                else:
                    add(p, i, 'coverage exclusion', line.strip(), '', reviewer, 'no source waiver in dv/cpu/cov/waivers')
    return rows

def write(rows, json_path, html_path):
    if json_path:
        p = Path(json_path); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(rows, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    if html_path:
        p = Path(html_path); p.parent.mkdir(parents=True, exist_ok=True)
        cols = ('file','line','rule','scope','reason','owner','lane','verdict','details')
        table = ''.join('<tr>' + ''.join('<td>'+html.escape(str(r[c]))+'</td>' for c in cols) + '</tr>\n' for r in rows)
        p.write_text('<!doctype html>\n<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary\n Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->\n<meta charset="utf-8"><title>Waiver register</title><style>body{font-family:sans-serif}table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:.3em;vertical-align:top}</style><h1>Waiver register</h1><table><tr>'+''.join('<th>'+c+'</th>' for c in cols)+'</tr>'+table+'</table>', encoding='utf-8')

def main():
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument('tree'); ap.add_argument('--json'); ap.add_argument('--html'); a = ap.parse_args()
    rows = audit(Path(a.tree).resolve()); write(rows, a.json, a.html)
    for r in rows:
        if r['verdict'] != 'PASS': print('{file}:{line}: {verdict}: {lane}: {rule}: {details}'.format(**r))
    print('Waivers: {} total, {} failures, {} warnings'.format(len(rows), sum(r['verdict']=='FAIL' for r in rows), sum(r['verdict']=='WARN' for r in rows)))
    return int(any(r['verdict']=='FAIL' for r in rows))
if __name__ == '__main__': raise SystemExit(main())

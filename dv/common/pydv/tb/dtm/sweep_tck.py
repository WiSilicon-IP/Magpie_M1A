#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Sequential v1.3a pin-level timing sweep; resume via --summarize-only."""
import argparse
import html
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / 'dv/common/pydv/out/tck_sweep/v13a'
CASES = [(8, .05), (8, .10)] + [(r, .05) for r in (8.3, 9.7, 12.5)] + [(r, 0) for r in (8, 9, 10, 12, 16, 24, 7.5, 7, 6, 5, 4, 3)]


def label(ratio, jitter):
    return f'{ratio:g}_j{jitter:g}'


def summarize(seeds):
    rows = []
    for ratio, jitter in CASES:
        folder = OUT / label(ratio, jitter)
        log = folder / 'sweep.log'
        content = log.read_text() if log.exists() else ''
        match = re.search(r'(\d+)/(\d+) PASS', content)
        counts = list(map(int, match.groups())) if match else None
        fails = re.findall(r'^\[(?:FAIL|ERROR)\].*$', content, re.M)
        first = fails[0] if fails else ''
        seed = re.search(r'\[FAIL\]\s+dtm\s+(\S+)\s+seed=\s*(\d+)', first)
        if seed:
            sim = folder / 'runs/dtm' / (seed[1] + '.' + seed[2]) / 'sim.log'
            if sim.exists():
                errors = re.findall(r'\[sb\] (.*)', sim.read_text())
                if errors: first += ' | ' + errors[0]
        rows.append(dict(ratio=ratio, jitter=jitter, counts=counts, signature=first,
                         complete=bool(counts and counts[1] == seeds)))
    passing = [r['ratio'] for r in rows if r['complete'] and r['counts'][0] == seeds]
    failures = [r['ratio'] for r in rows if r['complete'] and r['counts'][0] < seeds and r['ratio'] < 8]
    first_failure = max(failures, default=None)
    all_done = all(r['complete'] for r in rows)
    failed = [r['ratio'] for r in rows if r['complete'] and r['counts'][0] < seeds]
    safe_candidates = [v for v in passing if not failed or v > max(failed)]
    minimum = min(safe_candidates, default=None) if all_done else None
    margin = 8 / first_failure if first_failure else None
    page = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>v1.3a TCK sweep</title><h1>v1.3a TCK timing sweep</h1>',
            f'<p>Independent pin-level stress, {seeds} seeds per case, random initial phase, half-period jitter as shown. Incomplete cases are not passes. Stress isolates transport from known DM failures. A finite digital simulation does not establish metastability safety.</p>',
            '<table border="1"><tr><th>Period ratio</th><th>Jitter</th><th>Pass / runs</th><th>First failure</th></tr>']
    for r in rows:
        result = '/'.join(map(str, r['counts'])) if r['counts'] else 'not completed'
        page.append('<tr>' + ''.join('<td>' + html.escape(str(x)) + '</td>' for x in (r['ratio'], r['jitter'], result, r['signature'])) + '</tr>')
    page += [f'</table><p>Minimum sampled passing ratio above every observed failure (only after all cases complete): {minimum}; highest failing sampled ratio below 8: {first_failure}; design limit / that ratio: {margin}. These values are empirical, not a physical guarantee.</p>',
             '<p>The reworked RTL uses two-flop TCK/TMS/TDI synchronizers and core-domain edge detection. At 8:1 with 50% duty, each nominal half-period lasts four core cycles; the RTL states that the synchronized falling edge reaches the TDO register in at most three cycles, leaving one cycle before the next host rising edge, excluding metastability. Jitter reduces individual half-periods, so an average period of 8:1 does not ensure the stated four-cycle half-period. Setup and hold at the input synchronizers and physical CDC safety require separate timing and CDC analysis.</p></html>']
    OUT.mkdir(parents=True, exist_ok=True)
    page = '\n'.join(page)
    (ROOT / 'dv/common/pydv/out/tck_sweep/index.html').write_text(page)
    (ROOT / 'build/jobs/pydv-jtag/tck_sweep.html').write_text(page)
    (OUT / 'results.json').write_text(json.dumps(rows, indent=2) + '\n')
    summary_file = ROOT / 'build/jobs/pydv-jtag/summary.json'
    summary = json.loads(summary_file.read_text())
    summary.update(min_tck_ratio=minimum, design_limit=8, margin_ratio=margin,
                   tck_sweep='complete' if all_done else 'incomplete')
    summary_file.write_text(json.dumps(summary, indent=2) + '\n')
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--summarize-only', action='store_true')
    parser.add_argument('--test', help='sweep a single named test separately')
    parser.add_argument('--ratios', help='comma-separated ratios for a single-test sweep')
    parser.add_argument('--seeds', type=int, default=10)
    args = parser.parse_args()
    if args.test:
        if args.summarize_only:
            parser.error('--summarize-only cannot be combined with --test')
        custom_rows = []
        cases = [(float(r), 0) for r in args.ratios.split(',')] if args.ratios else CASES
        for ratio, jitter in cases:
            folder = OUT / label(ratio, jitter) / args.test
            folder.mkdir(parents=True, exist_ok=True)
            cmd = ['nice', '-n', '10', 'dv/common/pydv/run.sh', '--ip', 'dtm', '--test', args.test,
                   '--seeds', str(args.seeds), '--jobs', '1', '--out', str(folder),
                   '--env', f'PYDV_TCK_RATIO={ratio}', '--env', 'PYDV_TCK_PHASE=random',
                   '--env', f'PYDV_TCK_JITTER={jitter}']
            with (folder / 'sweep.log').open('w') as log:
                subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False)
            content = (folder / 'sweep.log').read_text()
            result = re.findall(r'^\[(?:PASS|FAIL|ERROR|SKIP)\].*$', content, re.M)
            metrics = []
            for sim in sorted((folder / 'runs/dtm').glob(args.test + '.*/sim.log')):
                metrics.extend(re.findall(r'SBA image \d+ bytes: [^\n]+', sim.read_text()))
            custom_rows.append((ratio, jitter, ' | '.join(result) if result else 'no result', ' | '.join(metrics)))
        page = '<!doctype html><meta charset="utf-8"><title>Test sweep</title><h1>' + html.escape(args.test) + '</h1><table border="1"><tr><th>Ratio</th><th>Jitter</th><th>Results</th><th>Image throughput and retries</th></tr>'
        page += ''.join('<tr>' + ''.join('<td>' + html.escape(str(v)) + '</td>' for v in row) + '</tr>' for row in custom_rows)
        (ROOT / 'dv/common/pydv/out/tck_sweep' / (args.test + '.html')).write_text(page + '</table>')
        return
    if not args.summarize_only:
        for ratio, jitter in CASES:
            folder = OUT / label(ratio, jitter)
            folder.mkdir(parents=True, exist_ok=True)
            cmd = ['nice', '-n', '10', 'dv/common/pydv/run.sh', '--ip', 'dtm', '--test', 'jtag_tck_stress', '--seeds', str(args.seeds), '--jobs', '1', '--out', str(folder), '--env', f'PYDV_TCK_RATIO={ratio}', '--env', 'PYDV_TCK_PHASE=random', '--env', f'PYDV_TCK_JITTER={jitter}']
            print('Running', label(ratio, jitter), flush=True)
            with (folder / 'sweep.log').open('w') as log:
                subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False)
            summarize(args.seeds)
    summarize(args.seeds)

if __name__ == '__main__':
    main()

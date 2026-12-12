#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Run ported legacy directed tests (dv/cpu/regress/legacy/<test>/run.sh) in parallel.

--cov builds every test with VCS code coverage into <work>/vdb/<test>.vdb so the
coverage flow (dv/cpu/cov/vcs) can merge them with urg -flex_merge modules.
"""
import argparse, concurrent.futures, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'flow' / 'lib'))
from throttle import wait_for_load, DEFAULT_JOBS  # shared CPU-load throttle

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CM = 'line+cond+branch+tgl+fsm'

def tests():
    return sorted(p.name for p in HERE.iterdir() if (p / 'run.sh').is_file())

def run(name, work_root, cov, timeout):
    work = work_root / 'tests' / name
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    env = os.environ.copy()
    # LEGACY_VCS_EXTRA: extra compile options for every test (e.g. +define+M1A_FETCH_DECOUPLED=1)
    env.update(MAGPIE_ROOT=str(ROOT), WORK=str(work), VCS_EXTRA=os.environ.get('LEGACY_VCS_EXTRA', ''),
               SIM_EXTRA='+vcs+lic+wait')
    if cov:
        env['VCS_EXTRA'] += f' -cm {CM} -cm_dir {work_root}/vdb/{name}.vdb -cm_hier {ROOT}/dv/cpu/cov/vcs/core.hier'
        env['SIM_EXTRA'] = f'-cm {CM} -cm_name {name} +vcs+lic+wait'
    wait_for_load()
    t0 = time.time()
    log = work / 'run.log'
    try:
        with log.open('w') as f:
            p = subprocess.run(['bash', str(HERE / name / 'run.sh')], cwd=work, env=env,
                               stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        rc = 'timeout'
    text = log.read_text(errors='replace')
    final = [l for l in text.splitlines() if l.startswith('LEGACY_TEST ')]
    ok = rc == 0 and bool(final) and final[-1].startswith(f'LEGACY_TEST PASS {name}')
    row = dict(test=name, status='PASS' if ok else 'FAIL', rc=rc, seconds=round(time.time() - t0, 1),
               final=final[-1] if final else '', log=str(log))
    print(json.dumps(row), flush=True)
    return row

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tests', nargs='*')
    ap.add_argument('-j', '--jobs', type=int, default=DEFAULT_JOBS)
    ap.add_argument('--cov', action='store_true')
    ap.add_argument('--work', default=str(ROOT / 'build/sim/cpuv-legacy'))
    ap.add_argument('--timeout', type=int, default=900)
    a = ap.parse_args()
    names = a.tests or tests()
    unknown = [n for n in names if n not in tests()]
    if unknown:
        ap.error(f'unknown tests: {unknown}')
    work_root = Path(a.work).resolve()
    (work_root / 'vdb').mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        rows = list(ex.map(lambda n: run(n, work_root, a.cov, a.timeout), names))
    summary = dict(passed=sum(r['status'] == 'PASS' for r in rows), total=len(rows), cov=a.cov, tests=rows)
    (work_root / 'results.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(f"legacy directed: {summary['passed']}/{summary['total']} PASS ({work_root}/results.json)")
    return 0 if summary['passed'] == summary['total'] else 1

if __name__ == '__main__':
    sys.exit(main())

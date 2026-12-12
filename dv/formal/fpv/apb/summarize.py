# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Collect only completed SBY results; UNKNOWN never means a counterexample."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[4]
out = root / 'build/formal/apb'
results = []
for ip in ('uart', 'gpio', 'timer', 'wdt', 'spi', 'i2c', 'can'):
    for group, properties in [('main', ('A1', 'A2', 'A3', 'A4', 'A5')), ('irq', ('A6',))]:
        status = 'NOT-RUN'
        failed = set()
        for mode in ('prove', 'bmc', 'bmc16'):
            directory = out / ('%s_%s_%s' % (ip, group, mode))
            status_file = directory / 'status'
            value = status_file.read_text().split()[0] if status_file.exists() else ''
            if value == 'PASS':
                status = {'prove': 'PASS-unbounded', 'bmc': 'PASS-bounded(20)', 'bmc16': 'PASS-bounded(16)'}[mode]
                break
            if value == 'FAIL':
                trace = directory / 'engine_0/trace.vcd'
                status = 'FAIL(%s)' % trace.relative_to(root) if trace.exists() else 'ERROR(no counterexample trace)'
                log = directory / 'logfile.txt'
                if log.exists():
                    import re
                    failed = set(re.findall(r'failed assertion [^ ]*\.(A[1-6])(?:_\w+)?(?:\s|$)', log.read_text(), re.I))
                break
            if directory.exists():
                status = 'UNKNOWN'
        for prop in properties:
            results.append({'ip': ip, 'property': prop, 'status': ('UNKNOWN' if status.startswith('FAIL(') and prop not in failed else status)})
(root / 'dv/formal/fpv/apb/results.json').write_text(json.dumps(results, indent=2) + '\n')

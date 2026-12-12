#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Write depth-30 covers for cells not yet reached or proven in their configuration."""
import json
from pathlib import Path
P = Path(__file__).resolve().parent
rows = json.loads((P/'results.json').read_text())
for cfg in sorted({r['config'] for r in rows}):
    remaining = [r for r in rows if r['config'] == cfg and r['status'] in ('BOUNDED', 'PENDING')]
    preamble = (P/f'cover_{cfg}.sv').read_text().split('  X',1)[0]
    body = ''.join(f"  {r['label']}: cover property (@(posedge clk) {r['sv_expr']});\n" for r in remaining)
    (P/f'remaining_{cfg}.sv').write_text(preamble + body + 'endmodule\n')
    print(cfg, len(remaining))

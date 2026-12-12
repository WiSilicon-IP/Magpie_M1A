# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import csv,re
from pathlib import Path
text=Path('firmware.disasm').read_text()
assert len(re.findall(r'^\s+[0-9a-f]*[26ae]:\s+[0-9a-f]{8}\s',text,re.M))>=12
for op in ('lw','mul','div'): assert re.search(r'[26ae]:\s+[0-9a-f]{8}\s+'+op+r'\b',text)
assert len(re.findall(r'[26ae]:\s+[0-9a-f]{8}\s+bne\b',text))>=2
m=re.search(r'^\s+([0-9a-f]+):\s+([0-9a-f]{8})\s+addi\s+a6',text,re.M); assert m
rows=list(csv.DictReader(open('dut_commit.trace'))); assert len(rows)>=30
assert int(m.group(1),16) not in {int(r['pc'],16) for r in rows}

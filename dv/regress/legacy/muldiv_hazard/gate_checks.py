# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import csv
from pathlib import Path
rows=list(csv.DictReader(open('dut_commit.trace')))
assert len(rows)==45
for i, vals in {9:('0000001e','032482b3','5','000000b9'),10:('00000022','0322c333','6','00000025'),35:('00000080','034accb3','25','80000000'),44:('000000a2','0000137d','6','00000025')}.items():
 assert tuple(rows[i][k] for k in ('pc','instr','rd','wdata'))==vals
text=Path('firmware.disasm').read_text()
for ins in ('mul','div','rem','divu','remu','sw','lw','bne','ebreak'): assert ins in text

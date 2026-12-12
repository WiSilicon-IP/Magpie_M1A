# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import csv
rows=list(csv.DictReader(open('misalign_events.csv')))
assert len(rows)==3
for row,(kind,cause) in zip(rows, [('load','00000004'),('load','00000004'),('store','00000006')]):
 assert row['kind'].strip()==kind and row['mcause']==cause and int(row['mtval'],16)&3==1
assert len({row['mtval'] for row in rows})==1

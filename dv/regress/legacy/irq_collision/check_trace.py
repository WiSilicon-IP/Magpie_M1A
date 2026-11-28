# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import csv
from collections import Counter
from pathlib import Path
rows=list(csv.DictReader(Path("irq_collision.trace").open()))
groups={}
for r in rows: groups.setdefault(r["event"], []).append(r)
expected={"inject_initial":1,"inject_samecycle":1,"inject_delayed":1,"irq_entry":2,"mepc_store":2,"mret":2,"resume":1}
for event,n in expected.items(): assert len(groups.get(event, [])) == n, (event,groups.get(event))
a,b=groups["irq_entry"]
assert (a["idx"],a["pc"],a["value"]) == ("1","00000080","00000082")
assert b["idx"] == "2" and int(b["value"],16)>0x82
assert groups["inject_samecycle"][0]["idx"] == groups["inject_delayed"][0]["idx"] == "1"
print("PASS: collision trace gate assertions")

# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
from pathlib import Path
s=Path("sim.log").read_text()
assert "CSR mepc write/read observed=00000082 expected=00000082" in s
for i,(pc,cause) in enumerate(zip(("00000080","0000008e","00000098","000000a0","000000a8"),("00000002","00000002","00000002","00000003","00000004"))):
 assert f"RESULT idx={i} observed_mepc={pc} expected_mepc={pc} handler_mepc={pc} mcause={cause}" in s
print("PASS: mepc gate assertions")

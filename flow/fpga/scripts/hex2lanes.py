#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""hex2lanes.py WORD.hex OUTPREFIX [WORDS]

Split a sw/ ROM image (one 32-bit little-endian word per line, from
sw/tools/bin2hex.py) into the FPGA ROM init files:
  OUTPREFIX.b0 .. .b3  one byte per line, lane l = word bits 8l+7:8l, padded
                       to WORDS lines ($readmemh for flow/fpga/rtl/soc_mem_fpga.v)
  OUTPREFIX.mem        updatemem image: 32-bit words from address 0
"""
import sys
from pathlib import Path

src, prefix = Path(sys.argv[1]), sys.argv[2]
words_total = int(sys.argv[3]) if len(sys.argv) > 3 else 4096
words = [int(l, 16) for l in src.read_text().split() if l.strip()]
if len(words) > words_total:
    sys.exit(f"hex2lanes: {len(words)} words exceed the {words_total}-word ROM")
words += [0] * (words_total - len(words))
for lane in range(4):
    Path(f"{prefix}.b{lane}").write_text(
        "".join(f"{(w >> (8 * lane)) & 0xFF:02x}\n" for w in words))
Path(f"{prefix}.mem").write_text(
    "@00000000\n" + "".join(f"{w:08X}\n" for w in words))

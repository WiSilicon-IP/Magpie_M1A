#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""bin -> $readmemh hex, one little-endian 32-bit word per line, padded to N words."""
import sys

data = open(sys.argv[1], "rb").read()
words = int(sys.argv[3]) if len(sys.argv) > 3 else (len(data) + 3) // 4
if len(data) > 4 * words:
    sys.exit("bin2hex: %d bytes do not fit %d words" % (len(data), words))
data += b"\x00" * (4 * words - len(data))
with open(sys.argv[2], "w") as f:
    for i in range(0, len(data), 4):
        f.write("%08x\n" % int.from_bytes(data[i:i + 4], "little"))

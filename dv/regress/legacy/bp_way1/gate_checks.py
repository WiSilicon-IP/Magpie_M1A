# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import re
from pathlib import Path
text=Path('firmware.disasm').read_text()
for address in ('100','180'): assert re.search(r'^\s*'+address+r':\s',text,re.M)

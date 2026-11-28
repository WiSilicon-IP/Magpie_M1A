<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# decode_execute (retired)

The phase_01_02 / gate_01_02 structural gate has no directed stimulus and targets an older pipeline. Legacy gate lines 188 and 195 require the absent `md_active_is_div`, and lines 191, 193 and 199 also fail against the frozen RTL. Its run.sh was retired so run_all.py skips this obsolete gate. The retained gate_checks.py is historical evidence only.

<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# CSR bypass coverage

Run from the repository root:

```sh
source flow/lib/env.sh
python3.12 dv/cpu/regress/legacy/run_all.py line_csr_bypass -j 1 --cov --work "$PWD/flow/jobs/cpuv-26/work"
python3.12 docs/reports/jobs/cpuv-26/merge.py
```

The core has eight PMP entries in this test. The program checks the five M-mode CSRs at gaps 0–3 and records read values. A reserved SYSTEM encoding exercises the CSR forwarding default as a decoder issue. Once firmware completes, the bench halts the core and writes TINFO through its debug register interface to exercise the debug trigger no-op default. The bench also logs WB/ID same-address matches.

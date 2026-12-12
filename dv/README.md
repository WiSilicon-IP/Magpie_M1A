<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# dv — design verification

- [cpu](cpu) holds CPU testbenches, directed tests, regressions, coverage and the verification plan.
- [soc](soc) tests the integrated system with [firmware](../sw/tests) and includes DCLS fault injection.
- [common](common) holds shared checkers, fixtures and Python DV.
- [formal](formal) contains the CPU properties and block proofs. [perf](perf) contains performance harnesses.
- [scripts](scripts) provides the shared runners for the current core.

Run from the repository root after sourcing `flow/lib/env.sh`.

```bash
make -C dv/cpu/regress all
bash dv/soc/run_soc_tests.sh
bash dv/formal/cpu/run.sh control reach
bash dv/formal/fpv/run_fpv.sh -r m1a -d 12 -m prove lockstep_cmp
```

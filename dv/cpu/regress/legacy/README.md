<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# dv/cpu/regress/legacy — directed tests ported from the frozen legacy repo

Source of truth for the original stimulus: the frozen legacy repo
(`legacy` remote, with its checkout specified by `LEGACY_REPO` when needed, `flow/v2_pipeline/phase_*`, gates in `tests/gates/`).
Legacy ran them under Verilator (some under VCS); here every test runs under **VCS** against the
current `rtl/` (the CPU RTL is frozen and identical to legacy `IP/cpu_m1/rtl` apart from comments).

## Contract (every test directory must follow it)

```
dv/cpu/regress/legacy/<test>/
  run.sh        # entry point, bash, executable
  tb_*.v        # testbench(es), adapted for VCS
  *.S *.lds     # firmware sources (no prebuilt .hex/.elf committed)
  *.py          # optional checker (Spike lockstep etc.)
  README.md     # 5-10 lines: legacy phase/gate it came from, what it checks, pass criterion
```

`run.sh` is called by `run_all.py` with these environment variables:

| var | meaning |
|---|---|
| `MAGPIE_ROOT` | repo root (set by `source flow/lib/env.sh`) |
| `WORK` | empty scratch dir for ALL outputs (build, firmware, logs). Never write into the source dir. |
| `VCS_EXTRA` | extra VCS compile options (coverage: `-cm ... -cm_dir ...`). Append to the vcs command line. |
| `SIM_EXTRA` | extra simv runtime options (coverage: `-cm ... -cm_name ...`). Append to every simv invocation. |

Rules for `run.sh`:
- `set -euo pipefail`; compile with `vcs -full64 -sverilog -timescale=1ns/1ns +incdir+$MAGPIE_ROOT/rtl`
  and the RTL files from `$MAGPIE_ROOT/rtl` (`dv/cpu/regress/legacy/rtl_files.sh` prints the canonical list;
  SoC models such as the debug module may come from `$MAGPIE_ROOT/soc` read-only).
- Firmware: `riscv64-unknown-elf-gcc` on PATH, built into `$WORK`.
- Self-checking: exit 0 only when every check passes, and print exactly one final line
  `LEGACY_TEST PASS <test>` (or `LEGACY_TEST FAIL <test> <reason>` and exit non-zero).
- Spike lockstep tests compare against `spike` on PATH per commit (reuse `dv/cpu/regress/spike_commit.py`).
  The only accepted DUT/Spike difference is mtval = 0 on an illegal 16-bit instruction.
- Must run in < 5 min and in parallel with other tests (no fixed paths outside `$WORK`).

Run everything: `source flow/lib/env.sh && python3.12 dv/cpu/regress/legacy/run_all.py [-j 4] [--cov] [tests...]`

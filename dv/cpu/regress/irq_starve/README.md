<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Level interrupt latency sweep

Run from any directory after the repository toolchain is installed:

```sh
source flow/lib/env.sh
bash dv/cpu/regress/irq_starve/run.sh /absolute/path/to/output
```

The default output is `build/jobs/m2-irqstarve-10/standalone`. The test builds `cpu_m1_top`, four RV32IM programs, and a behavioral memory. Instruction and data transactions use the same selected programmable latency, 0 through 4. It holds MEIP high from each reset-relative cycle 300 through 339 (one simulation per phase) until termination. The four programs exercise an arithmetic/branch loop, call/return loop, load/branch loop, and multiply/divide/branch loop.

`results.csv` records the interval from assertion at a falling edge to writeback of the first handler instruction. `SLOW` means more than 50 cycles; a missing handler after 1,000 cycles is `TIMEOUT`. The script exits nonzero for either result or a simulation error. This is a bounded timing test, not a proof of interrupt progress or of correct return from the handler; the handler deliberately loops. Latency includes instruction fetch and pipeline time after acceptance. Memory model latency is a handshake parameter and should not be equated directly with the SoC memory macro's latency parameter.

<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# M1A VCS / Spike regression

Run from the repository root:

```sh
source tools/env/env.sh
make -C dv/regress all
```

Requires VCS, `patch`, Python 3.12, and the RISC-V GCC/binutils and Spike in `tools/env/env.sh`. Obtain the pinned upstream suite once:

```sh
export ARCH_TEST="$MAGPIE_ROOT/build/deps/riscv-arch-test"
git clone https://github.com/riscv-non-isa/riscv-arch-test.git "$ARCH_TEST"
git -C "$ARCH_TEST" checkout a3b7f0c2cf89652b8a0cba3146890c512ff8ba44
```

Set `ARCH_TEST` to the checkout at that revision. The runner makes a disposable copy of the required directories and applies `arch/ibex-rv32imc.patch`, derived from the legacy Ibex-vendored suite. Results, simulator build products, firmware, traces, and logs are under `flow/sim/work/m1-lockstep-01/`. The HTML report and machine-readable totals are written to `flow/jobs/m1-lockstep-01/`. Each invocation runs 20 fixed random seeds and two directed programs, then the 74 architecture signature tests, and exits nonzero on errors or mismatches.

GNU binutils 2.47 rejects the legacy JALR macro's `la x0, 5b`. `arch/binutils-x0.patch` replaces that setup instruction pair with fixed-width `auipc x0,0; addi x0,x0,0`, which likewise has no architectural effect; the actual JALR x0 test is unchanged.

For riscv-dv, set `RISCVDV_SOURCE` to the upstream generator checkout before running `make -C dv/regress/riscvdv campaign`. Optionally set `SPIKE` and `SPIKE_SOURCE` to the Spike executable and source checkout; the source checkout is only used for version reporting.

### Data-port wait states

The lockstep benches accept `+DLAT_MIN=N +DLAT_MAX=M` (inclusive,
nonnegative cycles per data access), with a separate deterministic generator
seeded by `+SEED`. Both bounds default to zero. `+DLAT_MODE=0` (the default)
waits before accepting the access and drives the read bus invalid during the
wait. `+DLAT_MODE=1` accepts the access at issue, applies writes immediately,
and holds the previous read data until the last post-issue busy edge, matching
cpu_m1_top wrapper timing. The interrupt bench retains its independent random
stall injection; `+STALL_DENSITY=0` disables that injection.

The random regression and riscv-dv campaigns select a deterministic mode and
fixed latency for each seed. Latencies range from 0 through 4, weighted toward
1 through 3. The random regression accepts `REGRESS_DLAT=N` and
`REGRESS_DLAT_MODE=0|1` overrides, including for directed tests; absent an
override, directed tests use zero latency and mode 0. Each lockstep result
records `dlat` and `dlat_mode`. `STALL_FORWARD_COVER` reports the mode,
post-issue wait cycles, and load-forwarding counts under stall; counts are
stalled cycles, not distinct instructions. Limit campaign concurrency to four
simulations or less.

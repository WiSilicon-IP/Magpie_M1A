<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Interrupt and fetch latency sweep

Run from the repository root: `source flow/lib/env.sh; dv/cpu/regress/irq_latency/run.sh [output-directory]` (VCS and RISC-V toolchain required). The script builds a small RV32IC firmware and `cpu_m1_top` with a single-outstanding native instruction memory. Latency 0 is combinational; for 1..6 the memory latches a request and asserts ready after the chosen number of clocks. Data is valid on the ready edge, and the wrapper registers it for the following core cycle. The data port is always ready; this program makes no data accesses.

For each latency it asserts MSIP at testbench cycles 80..119 until the CPU takes it. It checks the redirect fetch address when redirect and fallback cross-boundary detection coincide, rejects synchronous traps, and requires one handler entry and increment. `results.csv` lists all 280 combinations. A FAIL can mean an incorrect redirect fetch address even if the processor later recovers without a synchronous trap. Interrupt phase is the testbench cycle after reset release, not an architectural time. This is a bounded directed test, not an exhaustive proof of interrupt or memory behavior. The script exits nonzero if any run fails.

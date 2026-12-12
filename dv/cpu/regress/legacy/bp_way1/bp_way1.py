#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""phase_03_15 bp_way1 — directed 2-way BTB associativity, per-commit Spike lockstep up to the terminal store.

The program is purely deterministic (always-taken aliasing branches in a loop), so unlike the
async-IRQ slices all commits before the terminal MMIO store are compared against Spike.
Spike faults at that store, which the DUT checks separately. The coverage run exercises the u_bp second-way path
(rd_hit1 / predict_from_way1 / valid1 / way1 counter) toggling — the one genuinely-reachable
u_bp gap the random farm never hits (the rest of u_bp's untoggled is address-range-limited high
PC/tag bits + sticky valid, classified as structural waiver in classify_ifu_bp_waiver.py)."""

from __future__ import annotations

import sys
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__import__("os").environ["MAGPIE_ROOT"]) / "dv/cpu/regress"))
from spike_commit import (
    compare_commits,
    parse_dut_commits,
    parse_spike_commits,
    run_spike,
    write_commit_csv,
)

ROOT = Path.cwd()
SPIKE_BASE = 0x8000_0000
SPIKE_LOG = ROOT / "spike.log"
DUT_TRACE = ROOT / "dut_commit.trace"
SPIKE_TRACE = ROOT / "spike_commit.trace"
EBREAK_INSTRS = {0x0010_0073, 0x0000_9002}   # ebreak / c.ebreak terminate both models


def main() -> int:
    run_spike(work_dir=ROOT, elf=ROOT / "firmware_spike.elf", log=SPIKE_LOG, instructions=400)
    dut = parse_dut_commits(DUT_TRACE)
    terminal = {"pc": 0x194, "instr": 0x01ff2023, "rd": 0, "wdata": 0}
    if not dut or any(dut[-1][k] != v for k, v in terminal.items()):
        raise ValueError("DUT did not end at the expected terminal MMIO store")
    log = SPIKE_LOG.read_text()
    if "exception trap_store_access_fault, epc 0x80000194" not in log or "tval 0x10000000" not in log:
        raise ValueError("Spike did not reach the expected terminal MMIO store")
    dut_prefix = dut[:-1]
    spike = parse_spike_commits(SPIKE_LOG, limit=len(dut_prefix), pc_base=SPIKE_BASE,
                                stop_instrs=EBREAK_INSTRS)
    write_commit_csv(SPIKE_TRACE, spike)
    ok, message = compare_commits(dut_prefix, spike, label="bp_way1 lockstep through terminal store")
    ok = ok and len(spike) >= 40        # the 16-iter loop must actually run
    (ROOT / "bp_way1_report.md").write_text(
        "# Phase 3.15 Branch-Predictor 2-Way (way1) Directed Lockstep Report\n\n"
        f"Status: {'pass' if ok else 'fail'}\n\n"
        f"Result: {message} ({len(spike)} commits)\n\n"
        "Deterministic aliasing-branch loop (brA@0x100 tag2 / brB@0x180 tag3, same BTB set 0) "
        "-> fills both predictor ways. per-commit Spike lockstep up to the terminal store (Spike faults on that MMIO access). The --coverage "
        "island toggles the way1 read/predict path (rd_hit1 / predict_from_way1) that the random "
        "farm leaves cold.\n",
        encoding="utf-8",
    )
    print(("PASS: " if ok else "FAIL: ") + f"{message} ({len(spike)} commits)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

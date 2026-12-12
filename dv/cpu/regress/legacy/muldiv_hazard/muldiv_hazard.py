#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Compare mul/div hazard DUT commit trace against Spike."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__import__("os").environ["MAGPIE_ROOT"]) / "dv/cpu/regress"))
from spike_commit import compare_commits, parse_dut_commits, parse_spike_commits, run_spike, write_commit_csv


ROOT = Path.cwd()
SPIKE_BASE = 0x8000_0000


def main() -> int:
    run_spike(
        work_dir=ROOT,
        elf=ROOT / "firmware_spike.elf",
        log=ROOT / "spike.log",
        pc_base=SPIKE_BASE,
        instructions=220,
    )
    dut = parse_dut_commits(ROOT / "dut_commit.trace")
    spike = parse_spike_commits(
        ROOT / "spike.log",
        limit=len(dut),
        pc_base=SPIKE_BASE,
        stop_instrs={0x0000_9002},
        normalize_wdata_base=False,
    )
    for drow, srow in zip(dut, spike):
        raw = srow["wdata"]
        if SPIKE_BASE <= raw < SPIKE_BASE + 0x10000 and drow["wdata"] == raw - SPIKE_BASE:
            srow["wdata"] = raw - SPIKE_BASE
    write_commit_csv(ROOT / "spike_commit.trace", spike)
    ok, message = compare_commits(dut, spike, label="muldiv hazard lockstep")
    (ROOT / "muldiv_hazard_report.md").write_text(
        "# Phase 3.7 Mul/Div Hazard Lockstep Report\n\n"
        f"Status: {'pass' if ok else 'fail'}\n\n"
        f"Result: {message}\n\n"
        "Compared fields: `pc`, `instr`, `rd`, `wdata`.\n\n"
        "Scope: directed mul/div stall, result-latch, forwarding, load-use, "
        "divide-by-zero, and overflow regression. This is not random DV or "
        "coverage closure.\n",
        encoding="utf-8",
    )
    print(("PASS: " if ok else "FAIL: ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

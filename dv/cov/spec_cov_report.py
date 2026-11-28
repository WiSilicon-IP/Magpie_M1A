#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Merge spec_cross_cov.tsv files (dv/cov/spec_cross_cov.sv) and report holes.

  spec_cov_report.py -o out.json  label=<glob> [label=<glob> ...]

Each glob selects spec_cross_cov.tsv files of one stimulus source (suite). Only the main
core scope is counted (the lockstep shadow core sees the same stream). Every cell of the
kind x event matrix gets a goal class:
  R  required   : must be hit by the closure suites (merge gate checks a subset)
  O  optional   : informative, reachable but not part of the closure goal
  W  waived     : structurally unreachable / outside the scope, with a reason
Prints a text matrix and writes JSON: {kinds, events, goal, hits:{suite:{k,e:n}}, summary}.
"""
import argparse, collections, glob, json, os, sys

KINDS = ["br_taken", "br_not_taken", "jal", "jalr", "ras", "alu", "load", "store", "amo", "lr", "sc",
         "csr", "fence", "fence_i", "mret", "ecall_ebreak", "wfi", "muldiv", "illegal"]
EVENTS = ["clean", "mem_stall", "wb_irq", "wb_sync_trap", "wb_data_trap", "wb_mret", "wb_dret",
          "dbg_halt", "dbg_step", "wb_trigger", "wfi_enter", "wfi_wake", "dbg_resume", "self_pmp",
          "self_misalign", "self_trigger", "irq_pending", "haltreq", "ebreak_dbg", "amo_hold",
          "win_irq", "win_halt", "win_trap"]
MEMK = {"load", "store", "amo", "lr", "sc"}
CTRLK = {"br_taken", "br_not_taken", "jal", "jalr", "ras"}
NONBR = {"alu", "load", "store", "amo", "lr", "sc", "csr", "fence", "fence_i", "mret", "ecall_ebreak", "wfi", "muldiv"}

WAIVE_EVENT = {
    "wb_dret":    "dret in WB outside debug mode is an illegal-instruction trap (counted as wb_sync_trap); in debug mode no prediction is armed",
    "dbg_resume": "resume redirect leaves debug mode with an empty pipeline: no MEM instruction can be armed",
    "wfi_wake":   "WFI entry redirects and flushes MEM; the pipeline is empty while asleep",
    "ebreak_dbg": "covered as dbg_halt-class entry; kept informative",
}

def goal(k, e):
    if k == "illegal":
        return "O", "illegal encodings are informative"
    if e in WAIVE_EVENT:
        return ("O" if e == "ebreak_dbg" else "W"), WAIVE_EVENT[e]
    if e in ("self_pmp", "self_misalign", "self_trigger"):
        return ("R", "") if k in MEMK else ("W", "own-access faults exist only for memory instructions")
    if e == "amo_hold":
        return ("R", "") if k == "amo" else ("W", "two-beat hold exists only for read-modify-write AMOs")
    if e == "wb_trigger":
        return "O", "trigger in WB with a younger armed recovery: informative"
    if e == "mem_stall":
        return ("R", "") if (k in MEMK or k in CTRLK) else ("O", "")
    # (single-step was first assumed to drain the pipeline; the debug storm hit
    #  dbg_step with an armed MEM recovery, so it is a required cell)
    if e in ("win_halt", "dbg_step"):
        return ("R", "") if (k in MEMK or k in CTRLK) else ("O", "")
    if k in ("wfi",) and e in ("wfi_enter",):
        return "R", ""
    if k == "fence_i" and e in ("wb_data_trap", "wb_mret", "wfi_enter"):
        return "O", ""
    return "R", ""

SOC_STATES = ["armed", "window"]
SOC_EVENTS = ["sba", "ecc_ce", "ecc_ue", "ibus_err", "dbus_rerr", "dbus_berr", "wdt_rst", "safety_rst",
              "lockstep_err", "meip", "sys_reset"]
SOC_REQ = {("armed", e) for e in ("sba", "ecc_ce", "ecc_ue", "dbus_rerr", "wdt_rst", "safety_rst", "lockstep_err", "meip", "sys_reset")} | \
          {("window", e) for e in ("ibus_err", "sba", "meip")}

def load(globs):
    hits = {}
    ex = {}
    files = {}
    global SOC_HITS
    SOC_HITS = {}
    for lab, pat in globs:
        sh = collections.Counter(); SOC_HITS[lab] = sh
        h = collections.Counter(); x = collections.Counter(); n = 0
        for f in glob.glob(pat, recursive=True):
            n += 1
            for line in open(f, errors="replace"):
                p = line.rstrip("\n").split("\t")
                if len(p) != 5 or p[1] != "m": continue      # main core only
                if p[0] == "x": h[(int(p[2]), int(p[3]))] += int(p[4])
                elif p[0] == "ex": x[int(p[2])] += int(p[4])
                elif p[0] == "soc": sh[(SOC_STATES[int(p[2])], SOC_EVENTS[int(p[3])])] += int(p[4])
        hits[lab] = h; ex[lab] = x; files[lab] = n
    return hits, ex, files

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--require", default="", help="comma list of k:e cells that must be hit (exit 1 otherwise)")
    ap.add_argument("suites", nargs="+")
    a = ap.parse_args()
    globs = [s.split("=", 1) for s in a.suites]
    hits, ex, files = load(globs)
    tot = collections.Counter()
    for h in hits.values(): tot.update(h)
    G = {(ki, ei): goal(k, e) for ki, k in enumerate(KINDS) for ei, e in enumerate(EVENTS)}
    req = [c for c, g in G.items() if g[0] == "R"]
    req_hit = [c for c in req if tot[c] > 0]
    by_suite = {lab: sum(1 for c in req if h[c] > 0) for lab, h in hits.items()}
    holes = [f"{KINDS[k]}:{EVENTS[e]}" for (k, e) in req if tot[(k, e)] == 0]
    out = {
        "kinds": KINDS, "events": EVENTS,
        "goal": {f"{KINDS[k]}:{EVENTS[e]}": g for (k, e), g in G.items()},
        "hits": {lab: {f"{KINDS[k]}:{EVENTS[e]}": n for (k, e), n in h.items()} for lab, h in hits.items()},
        "ex_pred_taken": {lab: {KINDS[k]: n for k, n in x.items()} for lab, x in ex.items()},
        "files": files,
        "summary": {"required": len(req), "required_hit": len(req_hit), "by_suite": by_suite, "holes": holes},
    }
    stot = collections.Counter()
    for s in SOC_HITS.values(): stot.update(s)
    out["soc"] = {"states": SOC_STATES, "events": SOC_EVENTS, "required": sorted(f"{s}:{e}" for s, e in SOC_REQ),
                  "hits": {lab: {f"{s}:{e}": n for (s, e), n in h.items()} for lab, h in SOC_HITS.items()},
                  "holes": sorted(f"{s}:{e}" for s, e in SOC_REQ if stot[(s, e)] == 0)}
    json.dump(out, open(a.out, "w"), indent=1)
    print(f"SoC state x event: required {len(SOC_REQ) - len(out['soc']['holes'])}/{len(SOC_REQ)}; holes: {' '.join(out['soc']['holes'])}")
    w = max(len(k) for k in KINDS)
    print(f"spec x event: required {len(req_hit)}/{len(req)} hit ({100.0*len(req_hit)/max(1,len(req)):.1f} %)")
    for lab in hits: print(f"  {lab:24s} files={files[lab]:4d} required_hit={by_suite[lab]}")
    print(" " * (w + 1) + " ".join(f"{i:>2d}" for i in range(len(EVENTS))))
    for ki, k in enumerate(KINDS):
        row = []
        for ei in range(len(EVENTS)):
            g = G[(ki, ei)][0]; n = tot[(ki, ei)]
            row.append(" ." if g == "W" else (" #" if n else (" -" if g == "R" else "  ")))
        print(f"{k:>{w}s} " + " ".join(r for r in row))
    print("legend: # hit  - required hole  . waived ; events: " + ", ".join(f"{i}={e}" for i, e in enumerate(EVENTS)))
    if a.require:
        miss = [c for c in a.require.split(",") if c and tot[(KINDS.index(c.split(':')[0]), EVENTS.index(c.split(':')[1]))] == 0]
        if miss:
            print("REQUIRED CELLS NOT HIT:", " ".join(miss)); sys.exit(1)

if __name__ == "__main__":
    main()

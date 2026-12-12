#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# run.sh [work] [results.json formal-worktree]
#   Formal-seeded directed tests: replays lane/formal xcells cover traces on tb_xreplay.v (one
#   simv per formal configuration a0p0 / a1p0 / a1p8) with dv/cpu/cov/spec_cross_cov.sv bound, and
#   checks that every replay hits its target speculation x event cell.
#   Default seeds: dv/cpu/fault/xreplay/seeds (77 traces from lane/formal bb212e6, already converted).
#   With results.json + formal worktree: convert fresh traces with vcd2vec.py instead.
#   Writes <work>/xreplay.tsv (observer hits) and <work>/xreplay_summary.txt; exit 1 on a miss.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
W=$(readlink -m "${1:-$ROOT/build/sim/xreplay}")
RES=${2:+$(readlink -m "$2")}; FROOT=${3:+$(readlink -m "$3")}
source "$ROOT/flow/lib/env.sh" >/dev/null
rm -rf "$W"; mkdir -p "$W"
for cfg in a0p0:0:0 a1p0:1:0 a1p8:1:8; do
  IFS=: read -r c a p <<< "$cfg"
  magpie_throttle
  vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$ROOT/rtl" -top tb_xreplay -pvalue+tb_xreplay.RV32A=$a \
      -pvalue+tb_xreplay.PMP_ENTRIES=$p $(bash "$ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$ROOT/dv/cpu/fault/xreplay/tb_xreplay.v" \
      "$ROOT/dv/cpu/cov/spec_cross_cov.sv" -Mdir="$W/csrc_$c" -o "$W/simv_$c" > "$W/build_$c.log" 2>&1 \
      || { echo "build $c failed: $W/build_$c.log"; exit 1; }
done
/usr/bin/python3.12 - "$W" "$ROOT" "${RES:-}" "${FROOT:-}" <<'P'
import json, os, subprocess, sys
W, root, res, froot = sys.argv[1:5]
sys.path.insert(0, os.path.join(root, "dv/cpu/cov")); import spec_cov_report as R
seeds = os.path.join(root, "dv/cpu/fault/xreplay/seeds")
if res:
    cells = [c for c in json.load(open(res)) if c["status"] == "REACHABLE"]
else:
    cells = json.load(open(os.path.join(seeds, "manifest.json")))["seeds"]
hit = miss = 0; lines = []
for c in cells:
    d = f"{W}/{c['label']}"; os.makedirs(d, exist_ok=True)
    if res:
        n = subprocess.run(["/usr/bin/python3.12", f"{root}/dv/cpu/fault/xreplay/vcd2vec.py", os.path.join(froot, c["trace"]), f"{d}/vec.hex"],
                           capture_output=True, text=True)
        if n.returncode: lines.append(f"NOVEC {c['label']}"); miss += 1; continue
        nv = n.stdout.strip()
    else:
        vf = os.path.join(seeds, c["label"] + ".hex")
        os.system(f"cp {vf} {d}/vec.hex"); nv = str(c["cycles"])
    tsv = f"{d}/cov.tsv"
    subprocess.run(f"{W}/simv_{c['config']} +vcs+lic+wait -no_save +VEC={d}/vec.hex +NVEC={nv} +SPEC_COV_FILE={tsv} > {d}/sim.log 2>&1", shell=True)
    ki, ei = R.KINDS.index(c["class"]), R.EVENTS.index(c["event"])
    ok = False
    if os.path.exists(tsv):
        for l in open(tsv):
            p = l.split("\t")
            if len(p) == 5 and p[0] == "x" and p[1] == "m" and int(p[2]) == ki and int(p[3]) == ei: ok = True
        with open(f"{W}/xreplay.tsv", "a") as f: f.write(open(tsv).read())
    lines.append(f"{'HIT ' if ok else 'MISS'} {c['label']} ({c['config']}, {nv} cycles)")
    hit += ok; miss += not ok
open(f"{W}/xreplay_summary.txt", "w").write("\n".join(lines) + f"\nreplayed {len(cells)}: target cell hit {hit}, missed {miss}\n")
print(f"xreplay: {len(cells)} formal-seeded replays, target cell hit {hit}, missed {miss}")
sys.exit(1 if miss else 0)
P

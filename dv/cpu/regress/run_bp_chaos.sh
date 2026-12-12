#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# run_bp_chaos.sh [rate] — "the branch prediction is only a hint" regression (ERRATA-0028,
# lockstep gate G0). Builds the core regression (random lockstep vs Spike, directed,
# arch-test) with +define+BP_CHAOS=<rate>: rtl/bp.v then forces "predict taken" to an
# arbitrary nearby target about once every <rate> cycles, on any instruction. Every test
# must still give the same architectural result as without the define.
#   rate default 23. Very small rates (< ~10) starve the pipeline and time out.
#   Legacy IF only (+define+M1A_FETCH_DECOUPLED=0): fence_directed times out under chaos;
#   wrong-path fetches reach uninitialised testbench memory and the X never clears in
#   simulation (testbench artefact). Run that mode with CHAOS_EXCLUDE=fence_directed.
#   The decoupled fetch (default) decodes X-safely in simulation: nothing is excluded.
#   Extra compile options: CHAOS_VCS_EXTRA (e.g. +define+M1A_FETCH_DECOUPLED=0).
# The SoC suite takes the same define:  SOC_VCS_EXTRA="+define+BP_CHAOS=23" dv/soc/run_soc_tests.sh
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); cd "$ROOT"
source flow/lib/env.sh
RATE=${1:-23}
W=${CHAOS_WORK:-$ROOT/build/sim/bp_chaos_$RATE}
rm -rf "$W"
export REGRESS_REPORT="$W/report"   # never overwrite the committed build/jobs/m1-lockstep-01 report
make -C dv/cpu/regress all WORK="$W" \
  VCS_FLAGS="-full64 -sverilog -timescale=1ns/1ns +incdir+$ROOT/rtl +define+BP_CHAOS=$RATE ${CHAOS_VCS_EXTRA:-}" > "$W.log" 2>&1
rc=$?
grep -E '"(passed|total|failed|errors)"' "$W.log" | tr -d ' \n'; echo
echo "bp chaos rate=$RATE make rc=$rc (log: $W.log)"
# Judge per test: every random/directed lockstep and arch-test result must pass, except the
# tests named in CHAOS_EXCLUDE (space separated; empty by default, see the header).
CHAOS_EXCLUDE="${CHAOS_EXCLUDE:-}" /usr/bin/python3.12 - "$W" <<'PY2'
import json, os, sys, pathlib
w = pathlib.Path(sys.argv[1]); bad = []
excl = set(os.environ.get('CHAOS_EXCLUDE', '').split())
res = sorted((w/'lockstep').glob('*/result.json'))
for f in res:
    if f.parent.name in excl: continue
    if json.load(open(f)).get('status') != 'PASS': bad.append(f.parent.name)
ov = json.load(open(w/'arch/summary.json')).get('overall', {})
print('chaos: lockstep %d results (%d failing, excluded: %s), arch %s/%s' % (len(res), len(bad), ' '.join(sorted(excl)) or 'none', ov.get('passed'), ov.get('total')))
if bad: print('failing:', ' '.join(bad))
sys.exit(1 if bad or len(res) < 21 or not ov.get('total') or ov.get('passed') != ov.get('total') else 0)
PY2

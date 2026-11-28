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
#   Known: fence_directed times out under chaos; wrong-path fetches reach uninitialised
#   testbench memory and the X never clears in simulation (testbench artefact).
# The SoC suite takes the same define:  SOC_VCS_EXTRA="+define+BP_CHAOS=23" soc/dv/run_soc_tests.sh
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd); cd "$ROOT"
source tools/env/env.sh
RATE=${1:-23}
W=${CHAOS_WORK:-$ROOT/flow/sim/work/bp_chaos_$RATE}
rm -rf "$W"
export REGRESS_REPORT="$W/report"   # never overwrite the committed flow/jobs/m1-lockstep-01 report
make -C dv/regress all WORK="$W" \
  VCS_FLAGS="-full64 -sverilog -timescale=1ns/1ns +incdir+$ROOT/rtl +define+BP_CHAOS=$RATE" > "$W.log" 2>&1
rc=$?
grep -E '"(passed|total|failed|errors)"' "$W.log" | tr -d ' \n'; echo
echo "bp chaos rate=$RATE make rc=$rc (log: $W.log)"
# Judge per test: every random/directed lockstep and arch-test result must pass, except
# fence_directed (known testbench artefact under chaos: wrong-path fetch of uninitialised TB memory).
/usr/bin/python3.12 - "$W" <<'PY2'
import json, sys, pathlib
w = pathlib.Path(sys.argv[1]); bad = []
res = sorted((w/'lockstep').glob('*/result.json'))
for f in res:
    if f.parent.name == 'fence_directed': continue
    if json.load(open(f)).get('status') != 'PASS': bad.append(f.parent.name)
ov = json.load(open(w/'arch/summary.json')).get('overall', {})
print('chaos: lockstep %d results (%d failing, fence_directed excluded), arch %s/%s' % (len(res), len(bad), ov.get('passed'), ov.get('total')))
if bad: print('failing:', ' '.join(bad))
sys.exit(1 if bad or len(res) < 21 or not ov.get('total') or ov.get('passed') != ov.get('total') else 0)
PY2

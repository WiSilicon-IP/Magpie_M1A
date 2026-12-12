#!/usr/bin/env bash
# riscv-dv Spike lockstep campaign (M1A dv/cpu/regress/riscvdv flow) on core.
#   run_riscvdv.sh <work> [seeds=40] [jobs=4]
# Writes <work>/rvdv (per-seed runs), <work>/rvdv_report/summary.json and <work>/riscvdv.json.
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)   # repo root (works in any worktree)
W=$(realpath -m "${1:?work}"); SEEDS=${2:-40}; JOBS=${3:-4}; mkdir -p "$W/rvdv"
cd "$ROOT" && source flow/lib/env.sh >/dev/null 2>&1
export PATH=/opt/riscv/bin:$PATH RISCVDV_SOURCE=${RISCVDV_SOURCE_M1A:-$HOME/project/tools/src/riscv-dv}
export RISCVDV_WORK=$W/rvdv RISCVDV_REPORT=$W/rvdv_report
python3.12 dv/cpu/regress/riscvdv/setup.py > "$W/setup.log" 2>&1 || { echo "setup failed: $W/setup.log"; exit 2; }
( cd "$ROOT" && vcs -full64 -sverilog -q -timescale=1ns/1ns -f rtl/core.f dv/cpu/tb_m1a3_riscvdv.sv \
    -top tb_m1a3_riscvdv -Mdir="$W/rvdv/csrc" -o "$W/rvdv/simv" -l "$W/build.log" ) || { echo "build failed: $W/build.log"; exit 2; }
python3.12 dv/cpu/regress/riscvdv/campaign.py --seeds "$SEEDS" --jobs "$JOBS" --start-seed 2026090001 > "$W/campaign.log" 2>&1
rc=$?
( cd "${MAGPIE_SKILL:-$ROOT/../Magpie_skill}/lean/adapters" && python3.12 riscvdv_metrics.py "$W/rvdv" "$W/rvdv_report" "$W/riscvdv.json" ) >> "$W/campaign.log" 2>&1
python3.12 -c "import json;d=json.load(open('$W/rvdv_report/summary.json'));print('riscvdv',d['status'],'matched',d['total_matched_retired'],'div',d['divergences'],'errors',d['errors'],'seeds',len(d['seeds']))"
exit $rc

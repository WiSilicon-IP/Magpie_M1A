#!/usr/bin/env bash
# CoreMark on core under the SoC fastpath memory model (same harness as the Ibex comparison).
#   run_cm.sh <work>   TAGS="o2 ibex" (default): -O2 and the Ibex CoreMark port flags.
#   CM_VCS_EXTRA: extra VCS options, e.g. core parameters "-pvalue+tb_m1a3_cm.dut.RV32A=1".
# The ROM image is built by the M1A perf harness (flow/jobs/perf-opt/soc_cm/run.sh, build only: CFGS=""),
# so M1A, Ibex and m1a3 run the same binary.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P); W=${1:?work}; mkdir -p "$W"
cd "$ROOT" && source flow/lib/env.sh >/dev/null 2>&1
vcs -full64 -sverilog -q -timescale=1ns/1ps -f rtl/core.f dv/perf/tb_m1a3_cm.sv -top tb_m1a3_cm \
    ${CM_VCS_EXTRA:-} -Mdir="$W/csrc" -o "$W/simv" -l "$W/build.log"
TAGS=${TAGS:-o2 ibex}
for o in $TAGS; do
  opt=-O2; [ "$o" = ibex ] && opt=ibex
  SOC_CM_WORK="$W/rom_$o" CFGS="" CM_OPT=$opt bash "$ROOT/flow/jobs/perf-opt/soc_cm/run.sh" > "$W/rom_$o.log" 2>&1 || { echo "ROM build failed: $W/rom_$o.log"; exit 1; }
done
for o in $TAGS; do mkdir -p "$W/$o"; cp "$W/rom_$o/rom.hex" "$W/$o/"; ( cd "$W/$o" && "$W/simv" +vcs+lic+wait > sim.log 2>&1 ) & done
wait
for o in $TAGS; do echo "== $o"; grep -a 'crcfinal\|Total ticks\|M1A3_CM\|TRAP' "$W/$o/sim.log" | head -6; done

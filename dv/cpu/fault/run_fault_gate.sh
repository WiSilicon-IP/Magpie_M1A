#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# run_fault_gate.sh [work]  — cheap fault / speculation checks for tools/run_merge_gate.sh
#   1. SoC suite (LOCKSTEP=1, MEM_ECC=1, t28 memories) under predictor chaos, two settings:
#      rate 7 near targets, rate 11 inverted predictions, rate 13 near targets (irq-at-WB timing). Every test must pass with no lockstep /
#      ECC alarm (the prediction is a hint), and the ERRATA-0028 cells of the speculation x event
#      cross must be hit. (Far targets, mode 3, run nightly only: wrong-path fetches into unmapped
#      space are logged by the SoC bus-error unit, so test bus_errors cannot pass there — see the
#      lane/fault report, observation O-3.)
#   2. dv/cpu/fault/run_fi.py --profile gate (about 230 fault runs: SEU pairs LS0/LS1, shadow,
#      checker, stuck-at, latent, ECC 1/2/3-bit, bus stalls, bus errors, chaos).
#      Gate rules: no undetected corruption where lockstep / ECC claim coverage.
# Core-level chaos (random lockstep vs Spike, arch-test) is dv/cpu/regress/run_bp_chaos.sh.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); cd "$ROOT"
source flow/lib/env.sh >/dev/null
W=$(readlink -m "${1:-$ROOT/build/sim/fault_gate}"); rm -rf "$W"; mkdir -p "$W"
SHIM_PATH="$ROOT/dv/cpu/fault/shim:$PATH"
rc=0
LS="-pvalue+tb_magpie_soc.dut.LOCKSTEP=1 -pvalue+tb_magpie_soc.dut.MEM_ECC=1 dv/soc/lockstep_mon.sv -top lockstep_mon"
for cfg in "7 0" "11 1" "13 0"; do   # 13 0: covers alu:wb_irq on v1.4 (16-entry DM BTB timing)
  set -- $cfg
  tag=chaos$1_m$2
  if PATH="$SHIM_PATH" FAULT_VCS_ADD="$ROOT/dv/cpu/cov/spec_cross_cov.sv $ROOT/dv/cpu/fault/bp_chaos_bind.sv" \
       FAULT_VCS_ADD_SOC="$ROOT/dv/cpu/cov/soc_spec_cov.sv" \
       BP_CHAOS=$1 BP_CHAOS_MODE=$2 SPEC_COV_FILE="$W/$tag.tsv" SOC_WORK="$W/$tag" SOC_MEM=t28 SOC_VCS_EXTRA="$LS" \
       bash dv/soc/run_soc_tests.sh > "$W/$tag.log" 2>&1 && \
     grep -q "BP_CHAOS " "$W/$tag"/uart_tx/sim.log && \
     ! ls "$W/$tag"/*/sim.log | grep -v -e /safety/ -e /safety_cfg/ | xargs grep -l "LOCKSTEP_ERR" > /dev/null; then
    # (tests safety and safety_cfg raise safety errors on purpose: self-test, pins, reset reaction)
    echo "PASS soc $tag"
  else
    echo "FAIL soc $tag (see $W/$tag.log)"; rc=1
  fi
done
/usr/bin/python3.12 dv/cpu/cov/spec_cov_report.py -o "$W/spec_cov.json" \
  --require "load:clean,store:clean,load:mem_stall,store:mem_stall,csr:clean,alu:clean,alu:wb_irq,mret:clean" \
  "soc_chaos=$W/chaos*.tsv" > "$W/spec_cov.txt" 2>&1 && echo "PASS spec_cov" || { echo "FAIL spec_cov (see $W/spec_cov.txt)"; rc=1; }
# run_fi.py builds its own simvs (with bp_chaos_bind.sv): plain PATH, no shim
if /usr/bin/python3.12 dv/cpu/fault/run_fi.py "$W/fi" --profile gate --jobs 4 > "$W/fi.log" 2>&1; then
  echo "PASS fault_injection"
else
  echo "FAIL fault_injection (see $W/fi.log)"; rc=1
fi
exit $rc

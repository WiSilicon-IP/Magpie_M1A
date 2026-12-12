#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/fv_dbg_resume_stall"
mkdir -p "$WORK"
cd "$WORK"
trap 'rc=$?; if (( rc != 0 )); then echo "LEGACY_TEST FAIL fv_dbg_resume_stall exit_$rc"; fi' EXIT
vcs -full64 -sverilog -timescale=1ns/1ns "+incdir+$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb.v" -o "$WORK/simv" > compile.log 2>&1
source "$MAGPIE_ROOT/flow/lib/env.sh"
magpie_throttle
"$WORK/simv" +vcs+lic+wait ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:' sim.log
! grep -q 'FAIL:' sim.log
vcs -full64 -sverilog -timescale=1ns/1ns "+incdir+$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_bus $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb_bus.v" -o "$WORK/simv_bus" > compile_bus.log 2>&1
for latency in 4 7; do
  magpie_throttle
  "$WORK/simv_bus" +vcs+lic+wait "+ILAT=$latency" ${SIM_EXTRA:-} > "bus_${latency}.log" 2>&1
  grep -q '^PASS:' "bus_${latency}.log"
done
echo 'LEGACY_TEST PASS fv_dbg_resume_stall'

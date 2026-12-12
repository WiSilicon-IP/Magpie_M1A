#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
T=ctl2_stress
H="$MAGPIE_ROOT/dv/cpu/regress/legacy/irq_sweep"
cd "$WORK"
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" -top tb_irq_sweep -o simv ${VCS_EXTRA:-} \
    $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$H/tb_irq_sweep.v" > build.log 2>&1 \
    || { echo "LEGACY_TEST FAIL $T build (see $WORK/build.log)"; exit 1; }
/usr/bin/python3.12 "$MAGPIE_ROOT/dv/cpu/regress/legacy/$T/stress.py" --simv "$WORK/simv" --work "$WORK/sweep" \
    --jobs "${STRESS_JOBS:-${MAGPIE_JOBS:-3}}" --sim-extra "${SIM_EXTRA:-}" ${CTL2_ARGS:---lat 0:0,3:3 --slow-lat 8 --step 9 --pre 4 --post 2} \
    || { echo "LEGACY_TEST FAIL $T sweep (see $WORK/sweep/results.csv)"; exit 1; }
echo "LEGACY_TEST PASS $T"

#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# Interrupt x instruction-class x wait-state sweep. Contract: dv/cpu/regress/legacy/README.md
set -euo pipefail
T=irq_sweep
H="$MAGPIE_ROOT/dv/cpu/regress/legacy/$T"
cd "$WORK"
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" -top tb_irq_sweep -o simv ${VCS_EXTRA:-} \
    $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$H/tb_irq_sweep.v" > build.log 2>&1 \
    || { echo "LEGACY_TEST FAIL $T build (see $WORK/build.log)"; exit 1; }
SWEEP_WORKERS=${SWEEP_JOBS:-${MAGPIE_JOBS:-4}}
(( SWEEP_WORKERS > 4 )) && SWEEP_WORKERS=4
if /usr/bin/python3.12 "$H/sweep.py" --simv "$WORK/simv" --work "$WORK/sweep" --jobs "$SWEEP_WORKERS" \
      --sim-extra "${SIM_EXTRA:-}" ${SWEEP_ARGS:-}; then
  echo "LEGACY_TEST PASS $T"
else
  echo "LEGACY_TEST FAIL $T sweep (see $WORK/sweep/results.csv)"; exit 1
fi

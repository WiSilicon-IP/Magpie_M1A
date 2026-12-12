#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/dbg_csr_mmode_illegal"
mkdir -p "$WORK"
cd "$WORK"
trap 'rc=$?; if (( rc != 0 )); then echo "LEGACY_TEST FAIL dbg_csr_mmode_illegal exit_$rc"; fi' EXIT
vcs -full64 -sverilog -timescale=1ns/1ns "+incdir+$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb.v" -o "$WORK/simv" > compile.log 2>&1
"$WORK/simv" +vcs+lic+wait ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:' sim.log
! grep -q 'FAIL:' sim.log
echo 'LEGACY_TEST PASS dbg_csr_mmode_illegal'

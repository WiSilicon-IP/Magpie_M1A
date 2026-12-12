#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/csr_ro_unimpl"
mkdir -p "$WORK"
cd "$WORK"
trap 'rc=$?; if (( rc != 0 )); then echo "LEGACY_TEST FAIL csr_ro_unimpl exit_$rc"; fi' EXIT
source "$MAGPIE_ROOT/flow/lib/env.sh"
for entries in 0 4 8; do
  vcs -full64 -sverilog -timescale=1ns/1ns "+incdir+$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb -pvalue+tb.PMP_ENTRIES=$entries $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb.v" -o "$WORK/simv_$entries" > "compile_$entries.log" 2>&1
  magpie_throttle
  "$WORK/simv_$entries" +vcs+lic+wait ${SIM_EXTRA:-} > "sim_$entries.log" 2>&1
  grep -q '^PASS:' "sim_$entries.log"
  ! grep -q 'FAIL:' "sim_$entries.log"
done
echo 'LEGACY_TEST PASS csr_ro_unimpl'

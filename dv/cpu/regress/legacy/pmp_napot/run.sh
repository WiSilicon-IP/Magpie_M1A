#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
trap 'echo "LEGACY_TEST FAIL pmp_napot command failed"' ERR
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${MAGPIE_ROOT:?}" "${WORK:?}"
cd "$WORK"
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_pmp_napot -o "$WORK/simv" $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$DIR/tb_pmp_napot.v" > compile.log 2>&1
"$WORK/simv" ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS: NAPOT' sim.log
! grep -Eq 'FAIL|Error|ERROR|Fatal' sim.log
echo 'LEGACY_TEST PASS pmp_napot'

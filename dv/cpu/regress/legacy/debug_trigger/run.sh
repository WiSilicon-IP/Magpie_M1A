#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
trap 'echo "LEGACY_TEST FAIL debug_trigger command failed"' ERR
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${MAGPIE_ROOT:?}" "${WORK:?}"
mkdir -p "$WORK"
cd "$WORK"
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_debug_trigger -o "$WORK/simv" $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$DIR/dm.v" "$DIR/tb_debug_trigger.v" > compile.log 2>&1
source "$MAGPIE_ROOT/flow/lib/env.sh"
magpie_throttle
"$WORK/simv" +vcs+lic+wait ${SIM_EXTRA:-} | tee sim.log
if grep -Eq 'FAIL|Error|ERROR|Fatal|\$error' sim.log || ! grep -q '^PASS:' sim.log; then
  echo "LEGACY_TEST FAIL debug_trigger simulation"
  exit 1
fi
echo "LEGACY_TEST PASS debug_trigger"

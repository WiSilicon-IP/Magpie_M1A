#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
source "$MAGPIE_ROOT/flow/lib/env.sh"
mkdir -p "$WORK"; cd "$WORK"
magpie_throttle
vcs -full64 -sverilog -timescale=1ns/1ps +vcs+lic+wait +incdir+"$MAGPIE_ROOT/rtl" -top tb $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$MAGPIE_ROOT/dv/cpu/regress/legacy/wfi_wake_stall/tb.v" -o simv > build.log 2>&1
for mode in 0 1 2; do
  magpie_throttle
  ./simv +vcs+lic+wait +mode="$mode" | tee "sim-$mode.log"
  grep -q "^CASE PASS mode=$mode" "sim-$mode.log"
done
echo 'LEGACY_TEST PASS wfi_wake_stall'

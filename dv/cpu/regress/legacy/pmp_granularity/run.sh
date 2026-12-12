#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
source "$MAGPIE_ROOT/flow/lib/env.sh"
mkdir -p "$WORK"
cd "$WORK"
magpie_throttle
vcs -full64 -sverilog -timescale=1ns/1ps +vcs+lic+wait +incdir+"$MAGPIE_ROOT/rtl" -top tb_pmp_granularity \
    "$MAGPIE_ROOT/rtl/csr.v" "$MAGPIE_ROOT/dv/cpu/regress/legacy/pmp_granularity/tb_pmp_granularity.v" \
    -o simv > build.log 2>&1
magpie_throttle
if vcs -full64 -sverilog +vcs+lic+wait +incdir+"$MAGPIE_ROOT/rtl" -top tb_invalid \
    "$MAGPIE_ROOT/rtl/csr.v" "$MAGPIE_ROOT/dv/cpu/regress/legacy/pmp_granularity/tb_invalid.v" \
    -o invalid_simv > invalid_build.log 2>&1; then
    echo 'invalid PMP_GRANULARITY was accepted' >&2; exit 1
fi
grep -q 'PMP_GRANULARITY must be 0 to 10' invalid_build.log
magpie_throttle
./simv +vcs+lic+wait | tee sim.log
grep -q '^LEGACY_TEST PASS pmp_granularity' sim.log

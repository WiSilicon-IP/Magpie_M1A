#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
source "$MAGPIE_ROOT/flow/lib/env.sh"
mkdir -p "$WORK"; cd "$WORK"
magpie_throttle
vcs -full64 -sverilog -timescale=1ns/1ps +vcs+lic+wait +incdir+"$MAGPIE_ROOT/rtl" -top tb $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$MAGPIE_ROOT/dv/cpu/regress/legacy/mimpid_read_instruction/tb.v" -o simv > build.log 2>&1
magpie_throttle
./simv +vcs+lic+wait | tee sim.log
grep -q '^LEGACY_TEST PASS mimpid_read_instruction' sim.log

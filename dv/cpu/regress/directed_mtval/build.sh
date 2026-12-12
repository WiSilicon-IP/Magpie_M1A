#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../../.." && pwd)   # package root, script-relative
source "$root/flow/lib/env.sh"
job="$root/build/jobs/m1-mtval-04"
mkdir -p "$job/build"
cd "$job/build"
rtl=(rfu.v alu.v bmu.v idu.v ifu.v lsu.v csr.v trigger.v pmp.v mul.v div.v forward.v hazard.v bp.v ras.v bp_fa.v fetch.v cdec.v core.v)
for i in "${!rtl[@]}"; do rtl[$i]="$root/rtl/${rtl[$i]}"; done
vcs -full64 -sverilog -timescale=1ns/1ns "+incdir+$root/rtl" -top tb_riscvdv_lockstep -o "$job/simv" "${rtl[@]}" "$root/dv/cpu/regress/riscvdv/tb_riscvdv_lockstep.v" > "$job/build.log" 2>&1

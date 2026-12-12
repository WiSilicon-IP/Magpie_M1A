#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
cd "$ROOT"
source flow/lib/env.sh
source flow/lib/throttle.sh
work="$ROOT/flow/fpga/sim/ctrl/work"
mkdir -p "$work"
for ex in uart_hello wdt_reset; do
  for lane in 0 1 2 3; do
    if [[ ! -f "build/fpga/fw50/$ex/rom.b$lane" ]]; then
      echo "Missing ROM for $ex. Build it with: bash flow/fpga/scripts/build_fw.sh 50000000 build/fpga/fw50 $ex" >&2
      exit 1
    fi
  done
done
/usr/bin/tclsh > "$work/fpga.f" <<'TCL'
source flow/fpga/scripts/filelist.tcl
lassign [magpie_fpga_filelist [pwd]] srcs incs
foreach dir $incs {puts "+incdir+$dir"}
foreach src $srcs {puts $src}
TCL
magpie_throttle
vcs -full64 -sverilog -timescale=1ns/1ps +incdir+flow/fpga/sim/ctrl flow/fpga/rtl/magpie_pynq_ctrl.v flow/fpga/sim/ctrl/tb_ctrl_unit.sv -top tb_ctrl_unit -Mdir="$work/csrc_unit" -o "$work/unit" -l "$work/unit_compile.log" +vcs+lic+wait > "$work/unit_compile.stdout" 2>&1
vcs -full64 -sverilog -timescale=1ns/1ps +incdir+flow/fpga/sim/ctrl -f "$work/fpga.f" flow/fpga/rtl/magpie_pynq_ctrl.v flow/fpga/sim/ctrl/tb_ps_system.sv -top tb_ps_system -Mdir="$work/csrc_system" -o "$work/system" -l "$work/system_compile.log" +vcs+lic+wait > "$work/system_compile.stdout" 2>&1
magpie_throttle
(cd "$work"; ./unit +vcs+lic+wait | tee unit.log)
for ex in uart_hello wdt_reset; do
  mkdir -p "$work/$ex"
  cp "build/fpga/fw50/$ex/rom.b"{0,1,2,3} "$work/$ex/"
  magpie_throttle
  (cd "$work/$ex"; ../system +vcs+lic+wait "+test=$ex" | tee sim.log)
done

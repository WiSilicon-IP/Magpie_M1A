#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# Run the unmodified board firmware against the synthesizable FPGA shell.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
source flow/lib/env.sh
jobs=6
while getopts ':j:' opt; do
  case "$opt" in j) jobs=$OPTARG ;; *) echo "Usage: $0 [-j 1..6] [example ...]" >&2; exit 2 ;; esac
done
shift $((OPTIND-1))
if [[ ! "$jobs" =~ ^[1-6]$ ]]; then echo 'Parallelism must be between 1 and 6.' >&2; exit 2; fi
read -r -a available <<< "$(make -s -C sw list)"
examples=("$@")
if ((${#examples[@]} == 0)); then examples=("${available[@]}"); fi
declare -A seen=()
for ex in "${examples[@]}"; do
  if [[ -n ${seen[$ex]+present} ]]; then echo "Duplicate example: $ex" >&2; exit 2; fi
  seen[$ex]=1
  if [[ ! " ${available[*]} " == *" $ex "* ]]; then echo "Unknown example: $ex" >&2; exit 2; fi
  for lane in 0 1 2 3; do
    [[ -f "build/fpga/fw50/$ex/rom.b$lane" ]] || { echo "Missing ROM lane for $ex: build/fpga/fw50/$ex/rom.b$lane" >&2; exit 1; }
  done
done
work="$ROOT/build/fpga/sim"
mkdir -p "$work/run"
# Use the synthesis filelist expander so the selected RTL matches the board.
tclsh > "$work/fpga.f" <<'TCL'
source flow/fpga/scripts/filelist.tcl
lassign [magpie_fpga_filelist [pwd]] srcs incs
foreach dir $incs {puts "+incdir+$dir"}
foreach src $srcs {puts $src}
TCL
if ! vcs -full64 -sverilog -timescale=1ns/1ps -f "$work/fpga.f" flow/fpga/sim/tb_fpga_core.sv \
    -top tb_fpga_core -Mdir="$work/csrc" -o "$work/simv" -l "$work/vcs.log" >"$work/vcs.stdout" 2>&1; then
  tail -60 "$work/vcs.stdout"; echo 'VCS COMPILE FAILED' >&2; exit 1
fi
for ex in "${examples[@]}"; do
  d="$work/run/$ex"
  mkdir -p "$d"
  : > "$d/exit.status"
  cp "build/fpga/fw50/$ex/rom.b"{0,1,2,3} "$d/"
  magpie_throttle
  (cd "$d"; rc=0; "$work/simv" +vcs+lic+wait "+test=$ex" >sim.log 2>&1 || rc=$?; printf "%s\n" "$rc" >exit.status) &
  while (( $(jobs -rp | wc -l) >= jobs )); do wait -n || true; done
done
wait || true
printf '%-18s %-6s %-10s %s\n' EXAMPLE RESULT CYCLES 'UART'
failed=0
for ex in "${examples[@]}"; do
  log="$work/run/$ex/sim.log"
  result=$(awk -v ex="$ex" '$1=="RESULT" && $3==ex {print $2, $4; found=1} END {if (!found) print "FAIL cycles=-"}' "$log")
  status=${result%% *}; cycles=${result#*cycles=}
  if [[ ! -f "$work/run/$ex/exit.status" ]] || [[ $(cat "$work/run/$ex/exit.status") != 0 ]]; then status=FAIL; fi
  uart=$(awk '/^UART / {if (length($0)>5) {if (s!="") s=s " | "; s=s substr($0,6)}} END {print s}' "$log")
  printf '%-18s %-6s %-10s %s\n' "$ex" "$status" "$cycles" "$uart"
  [[ "$status" == PASS ]] || failed=1
done
exit "$failed"

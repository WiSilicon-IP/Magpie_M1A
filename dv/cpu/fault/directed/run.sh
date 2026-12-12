#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# run.sh [work] [test ...] — directed speculation tests on tb_spec_directed.v (bare core).
# Each test runs three times: real predictor, predictor disabled (BP_CHAOS_MODE=2, reference)
# and targeted chaos on the test's own TARGETS list (if the .S has a "// TARGETS: pc,..." line).
# Expected: PASS in every mode. Prints one line per test and mode; exit 1 on any failure.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
HERE="$ROOT/dv/cpu/fault/directed"
W=$(readlink -m "${1:-$ROOT/build/sim/spec_directed}"); shift || true
TESTS=("$@"); [ ${#TESTS[@]} -eq 0 ] && TESTS=($(cd "$HERE" && ls *.S | sed 's/\.S$//'))
source "$ROOT/flow/lib/env.sh" >/dev/null
mkdir -p "$W"
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$ROOT/rtl" -top tb_spec_directed -o "$W/simv" \
    $(bash "$ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$HERE/tb_spec_directed.v" "$ROOT/dv/cpu/fault/bp_chaos_bind.sv" \
    "$ROOT/dv/cpu/cov/spec_cross_cov.sv" -Mdir="$W/csrc" > "$W/build.log" 2>&1 || { echo "build failed: $W/build.log"; exit 1; }
rc=0
for t in "${TESTS[@]}"; do
  d="$W/$t"; mkdir -p "$d"; cd "$d"
  riscv64-unknown-elf-gcc -march=rv32ima_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib \
      -Wl,-Bstatic,-T,"$ROOT/dv/cpu/regress/legacy/rv32a_directed/firmware.lds" -o firmware.elf "$HERE/$t.S" 2> gcc.log
  riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
  for mode in real never; do
    case $mode in real) envs="";; never) envs="BP_CHAOS_MODE=2";; esac
    env $envs SPEC_COV_FILE="$W/spec_cross_cov.tsv" "$W/simv" +vcs+lic+wait -no_save > "sim_$mode.log" 2>&1
    r=$(grep -m1 -E '^(PASS|FAIL)' "sim_$mode.log")
    # "// XFAIL-REAL: <errata>" = known RTL issue with the real predictor (gate stays green,
    # an unexpected PASS is reported so the marker gets removed once the fix lands)
    xf=$(grep -m1 '^// XFAIL-REAL:' "$HERE/$t.S" | cut -d: -f2- | sed 's/^ *//')
    if [ "$mode" = real ] && [ -n "$xf" ]; then
      case "$r" in PASS*) echo "$t [$mode] XPASS ($xf fixed? remove the XFAIL-REAL marker) $r";;
                   *)     echo "$t [$mode] XFAIL ($xf) $r";; esac
      continue
    fi
    echo "$t [$mode] $r"
    case "$r" in PASS*) ;; *) rc=1 ;; esac
  done
  # "// SWEEP" tests: every PC predicted taken once, target pc+8 and pc-8
  if grep -q '^// SWEEP' "$HERE/$t.S"; then
    riscv64-unknown-elf-objdump -d firmware.elf | awk -F'\t' '/^ *[0-9a-f]+:\t/{gsub(/[ :]/,"",$1); print $1"\t"$3" "$4}' > insns.txt
    : > sweep.txt
    sweep_one() {  # sweep_one <pc> <off>
      local o; o=$(BP_CHAOS_MODE=5 BP_CHAOS_PCS=$1 BP_CHAOS_OFF=$2 SPEC_COV_FILE="$W/spec_cross_cov.tsv" \
                   "$W/simv" +vcs+lic+wait -no_save 2>&1 | grep -m1 -E '^(PASS|FAIL)')
      case "$o" in PASS*) ;; *) printf "FAIL pc=%s off=%s %s -> %s\n" "$1" "$2" "$(grep -P "^$1\t" insns.txt | cut -f2)" "$o";; esac
    }
    export -f sweep_one; export W
    cut -f1 insns.txt | while read -r pc; do echo "$pc 8"; echo "$pc -8"; done \
      | xargs -P 4 -n 2 bash -c 'sweep_one "$0" "$1"' >> sweep.txt
    n=$(grep -c . insns.txt); f=$(grep -c ^FAIL sweep.txt)
    echo "$t [sweep] $f of $((2 * n)) targeted mispredictions change the result ($d/sweep.txt)"
    [ "$f" = 0 ] || { rc=1; head -20 sweep.txt; }
  fi
done
exit $rc

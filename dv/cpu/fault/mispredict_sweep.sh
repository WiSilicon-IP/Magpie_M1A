#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# mispredict_sweep.sh <legacy-test> [work] [group]
#   Directed "every instruction is mispredicted once" sweep on a self-checking test of
#   dv/cpu/regress/legacy: the test is built once with dv/cpu/fault/bp_chaos_bind.sv, then re-run
#   with BP_CHAOS_MODE=5 (targeted) for groups of <group> (default 8) PCs at a time; a
#   failing group is bisected down to single PCs. Each reported PC is an instruction whose
#   misprediction (predicted taken, to pc+8) changes the test outcome.
#   Output: <work>/sweep.txt  ("FAIL <pc> <disasm> -> <first FAIL line>")
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
T=${1:?legacy test}; W=$(readlink -m "${2:-$ROOT/build/sim/sweep/$T}"); G=${3:-8}
source "$ROOT/flow/lib/env.sh" >/dev/null
export MAGPIE_ROOT=$ROOT
rm -rf "$W"; mkdir -p "$W"
export PATH="$ROOT/dv/cpu/fault/shim:$PATH" FAULT_VCS_ADD="$ROOT/dv/cpu/fault/bp_chaos_bind.sv"
[ "$(command -v vcs)" = "$ROOT/dv/cpu/fault/shim/vcs" ] || { echo "vcs shim not active (missing exec bit?): $ROOT/dv/cpu/fault/shim/vcs" >&2; exit 2; }
mkdir -p "$W/build"; WORK="$W/build" bash "$ROOT/dv/cpu/regress/legacy/$T/run.sh" > "$W/build.log" 2>&1 || { echo "baseline FAIL: $W/build.log"; exit 2; }
# rerun script = run.sh without compile / firmware-build lines
TD="$ROOT/dv/cpu/regress/legacy/$T"
grep -v -E '(^|[ ;(])(vcs|riscv64-unknown-elf-(gcc|objcopy|as|ld))[ ]' "$TD/run.sh" \
  | sed -e "s#\$(dirname \"\$0\")#$TD#g" -e "s#\$(dirname \"\${BASH_SOURCE\[0\]}\")#$TD#g" > "$W/rerun.sh"
elf=$(ls "$W"/build/*.elf 2>/dev/null | head -1)
[ -n "$elf" ] || { echo "no ELF in $W/build"; exit 2; }
riscv64-unknown-elf-objdump -d "$elf" | awk -F'\t' '/^ *[0-9a-f]+:\t/{gsub(/[ :]/,"",$1); print $1"\t"$3" "$4}' > "$W/insns.txt"
try() {   # try "<pc,pc,...>" -> 0 pass / 1 fail
  ( cd "$W/build" && BP_CHAOS_MODE=5 BP_CHAOS_PCS="$1" WORK="$W/build" timeout 300 bash "$W/rerun.sh" ) > "$W/last.log" 2>&1
  grep -q "LEGACY_TEST PASS" "$W/last.log"
}
bisect() {  # bisect <pc...>
  local pcs=("$@")
  if try "$(IFS=,; echo "${pcs[*]}")"; then return; fi
  if [ ${#pcs[@]} -eq 1 ]; then
    printf "FAIL %s %s -> %s\n" "${pcs[0]}" "$(grep -P "^${pcs[0]}\t" "$W/insns.txt" | cut -f2)" \
      "$(grep -m1 -E 'FAIL|mismatch|Error' "$W/last.log" | cut -c1-160)" | tee -a "$W/sweep.txt"
    return
  fi
  local h=$(( ${#pcs[@]} / 2 ))
  bisect "${pcs[@]:0:$h}"; bisect "${pcs[@]:$h}"
}
: > "$W/sweep.txt"
try "" || { echo "rerun without targeted predictions does not pass: $W/last.log"; exit 2; }
mapfile -t ALL < <(cut -f1 "$W/insns.txt")
for ((i = 0; i < ${#ALL[@]}; i += G)); do magpie_throttle; bisect "${ALL[@]:i:G}"; done
echo "$T: $(grep -c ^FAIL "$W/sweep.txt") of ${#ALL[@]} PCs change the outcome when mispredicted ($W/sweep.txt)"

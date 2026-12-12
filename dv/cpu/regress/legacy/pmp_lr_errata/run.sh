#!/bin/bash
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
source "$MAGPIE_ROOT/flow/lib/env.sh"
script="$MAGPIE_ROOT/dv/cpu/regress/legacy/pmp_lr_errata/directed.py"
for n in 4 8; do
  magpie_throttle
  /usr/bin/python3.12 "$script" --build --n "$n"
  for case in tor_lock lock reserved cfg_ones cfg_word1 lr_misaligned sc_misaligned amo_misaligned; do
    magpie_throttle
    /usr/bin/python3.12 "$script" --n "$n" --case "$case"
  done
  if [ "$n" = 8 ]; then
    magpie_throttle
    /usr/bin/python3.12 "$script" --n "$n" --case tor_cross
  fi
done
# Unsupported values must fail elaboration with an identifiable diagnostic.
mkdir -p "$WORK/invalid"
cd "$WORK/invalid"
magpie_throttle
if vcs -full64 -sverilog +vcs+lic+wait +incdir+"$MAGPIE_ROOT/rtl" -top csr \
    -pvalue+csr.PMP_ENTRIES=3 "$MAGPIE_ROOT/rtl/csr.v" -o simv > build.log 2>&1; then
  echo 'FAIL: unsupported PMP_ENTRIES elaborated'
  exit 1
fi
grep -q 'PMP_ENTRIES must be 0, 4 or 8' build.log
echo 'LEGACY_TEST PASS pmp_lr_errata' 

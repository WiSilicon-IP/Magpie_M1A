#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# Bounded formal check of soc/rtl/soc_icache.v (yosys-slang + SymbiYosys), DIRECT = 1 and 0:
#   bmc   : I01-I07 from reset with arbitrary memory content: free flash timing to depth 30,
#           prompt flash (FAST = 1) to depth 42
#   cover : C1-C8 (FAST = 1)
#   dv/formal/fpv/icache/run.sh [outdir]
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
export PATH="${FPV_OSS:-$HOME/tools/oss/oss-cad-suite}/bin:$PATH"
source "$ROOT/flow/lib/throttle.sh"
OUT=${1:-$ROOT/build/formal/fpv/icache}; mkdir -p "$OUT"; cd "$OUT"
status=0; pids=""
JOBS_ALL="1:0:bmc:${FV_IC_BMC:-30} 0:0:bmc:${FV_IC_BMC:-30} 1:1:bmc:${FV_IC_BMCF:-42} 0:1:bmc:${FV_IC_BMCF:-42} 1:1:cover:${FV_IC_COVER:-46} 0:1:cover:${FV_IC_COVER:-46}"
JOBS=${FV_IC_JOBS:-$JOBS_ALL}     # dir:fast:mode:depth, e.g. FV_IC_JOBS="1:1:cover:46"
for j in $JOBS; do IFS=: read dir fast mode depth <<< "$j"
 {
  job=icache_dir${dir}_fast${fast}_$mode
  cat > $job.sby <<EOF
[options]
mode $mode
depth $depth
[engines]
smtbmc bitwuzla
[script]
plugin -i slang
read_slang -D SYNTHESIS -D FORMAL --top fv_icache -G DIRECT=$dir -G FAST=$fast $ROOT/soc/rtl/soc_icache.v $ROOT/dv/formal/fpv/icache/fv_icache.sv
prep -top fv_icache
async2sync
EOF
  magpie_throttle
  ( nice sby -f $job.sby > $job.log 2>&1 ) & pids="$pids $!"
 }
done
wait $pids
for j in $JOBS; do IFS=: read dir fast mode depth <<< "$j"
  job=icache_dir${dir}_fast${fast}_$mode
  res=$(grep -o "DONE (\(PASS\|FAIL\|UNKNOWN\|ERROR\)[^)]*)" $job.log | tail -1)
  echo "$job: ${res:-NO RESULT}"
  case "$res" in *PASS*) ;; *) status=1; grep -i "error\|Assert failed\|Unreached cover\|BMC failed\|failed assertion" $job.log | head -8 ;; esac
done
exit $status

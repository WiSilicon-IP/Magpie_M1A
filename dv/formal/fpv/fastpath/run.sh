#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# Formal check of soc/rtl/soc_mem_fastpath.v (yosys-slang + SymbiYosys), FETCH_REG = 0 and 1:
#   prove : F01-F07, F09 by k-induction
#   bmc   : the same plus the bounded-response property F08, depth 40
#   cover : C1-C6
#   dv/formal/fpv/fastpath/run.sh [outdir]
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
export PATH="${FPV_OSS:-$HOME/tools/oss/oss-cad-suite}/bin:$PATH"
source "$ROOT/flow/lib/throttle.sh"
OUT=${1:-$ROOT/build/formal/fpv/fastpath}; mkdir -p "$OUT"; cd "$OUT"
status=0
for fr in 0 1; do for mode in prove bmc cover; do
  job=fastpath_fr${fr}_$mode
  case $mode in prove) depth=24; def="" ;; bmc) depth=40; def="-D FV_LIVE" ;; *) depth=30; def="" ;; esac
  cat > $job.sby <<EOF
[options]
mode $mode
depth $depth
[engines]
smtbmc bitwuzla
[script]
plugin -i slang
read_slang -D SYNTHESIS -D FORMAL $def --top fv_fastpath -G FETCH_REG=$fr $ROOT/soc/rtl/soc_mem_fastpath.v $ROOT/dv/formal/fpv/fastpath/fv_fastpath.sv
prep -top fv_fastpath
async2sync
EOF
  magpie_throttle
  nice sby -f $job.sby > $job.log 2>&1
  res=$(grep -o "DONE (\(PASS\|FAIL\|UNKNOWN\|ERROR\)[^)]*)" $job.log | tail -1)
  echo "$job: ${res:-NO RESULT}"
  case "$res" in *PASS*) ;; *) status=1; grep -i "error\|Assert failed\|Unreached cover\|BMC failed\|induction failed\|failed assertion" $job.log | head -8 ;; esac
done; done
exit $status

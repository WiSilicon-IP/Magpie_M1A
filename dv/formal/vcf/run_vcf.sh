#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# VC Formal (FPV) proofs for the SVA bind files in dv/formal/*_assert_bind.sv.
# Usage: source flow/lib/env.sh; dv/formal/vcf/run_vcf.sh [module ...]   (default: rfu alu forward lsu csr)
# Put vcf on PATH or set VC_STATIC_HOME to its installation directory.
# Outputs: build/sim/cpuv-formal/<mod>/ (session, logs, <mod>_props.tsv); summary in .../summary.tsv
set -u
ROOT=${MAGPIE_ROOT:?source flow/lib/env.sh first}
if [ -n "${VC_STATIC_HOME:-}" ]; then export PATH="$VC_STATIC_HOME/bin:$PATH"; fi
OUT=${FORMAL_OUT:-$ROOT/build/sim/cpuv-formal}
mods=("$@"); [ ${#mods[@]} -eq 0 ] && mods=(rfu alu forward lsu csr)
mkdir -p "$OUT"
run_one() {
  local mod=$1 d=$OUT/$1
  rm -rf "$d"; mkdir -p "$d"
  sed -e "s#@ROOT@#$ROOT#g" -e "s#__MOD__#$mod#g" -e "s#@OUT@#$d#g" "$ROOT/dv/formal/vcf/fpv_template.tcl" > "$d/run.tcl"
  # extra per-module constraints/settings, if any
  [ -f "$ROOT/dv/formal/vcf/${mod}_extra.tcl" ] && sed -i "/@EXTRA@/r $ROOT/dv/formal/vcf/${mod}_extra.tcl" "$d/run.tcl"
  sed -i "/@EXTRA@/d" "$d/run.tcl"
  (cd "$d" && vcf -batch -no_ui -fmode FPV -no_init -no_restore -session "$d/session" -f "$d/run.tcl" \
       -output_log_file "$d/vcf.log" > "$d/stdout.log" 2>&1)
  echo "$mod vcf_exit=$?" > "$d/exit.txt"
}
for m in "${mods[@]}"; do run_one "$m" & done
wait
{ printf "module\tproperty\tstatus\n"
  for m in "${mods[@]}"; do tail -n +2 "$OUT/$m/props.tsv" 2>/dev/null | sed "s/^/$m\t/"; done; } > "$OUT/summary.tsv"
cat "$OUT/summary.tsv"
# exit 0 only if every assert is proven and every module produced a property list
bad=$(tail -n +2 "$OUT/summary.tsv" | awk -F'\t' '$3!="proven"' | wc -l)
for m in "${mods[@]}"; do [ -s "$OUT/$m/props.tsv" ] || bad=$((bad+1)); done
[ "$bad" -eq 0 ] && echo "FORMAL PASS" || { echo "FORMAL FAIL ($bad)"; exit 1; }

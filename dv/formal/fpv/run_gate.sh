#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# run_gate.sh — fast formal regression for the merge gate (about 5 minutes).
#   dv/formal/fpv/run_gate.sh [outdir]
# Every job must end PASS (unbounded proofs, except E01 which is a directed witness):
#   csr_blk  prove  B01-B08 CSR WARL + PMP lock/TOR-lock/R0W1/cfg[6:5] (ERRATA-0013/0014/0015)
#   pmp_ref  prove  P01-P03 rtl/pmp.v == spec PMP model, 34-bit arithmetic (ERRATA-0020 / FV-PMP-01)
#   pmp_ref  bmc    E01 locked TOR [0, 4 GiB) with no permission must fault (ERRATA-0020 example)
#   lockstep_cmp prove L01-L08 cpu_m1_lockstep comparator / dual-rail error, shadow outputs cut (M1A v2.0)
#   ecc_codec    prove E01-E05 SEC-DED (39,32) codec with address folding
# The 3-stage core properties are in dv/formal/cpu/run.sh (bounded) and dv/formal/cpu/run_prove.sh.
# Exit status 0 only if all PASS. Results: <outdir>/summary.tsv (default build/formal/fpv/gate).
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
NAME="${1:-gate}"
export FPV_TIMEOUT="${FPV_TIMEOUT:-1200}"
OUT="$ROOT/build/formal/fpv/$NAME"
rm -rf "$OUT"
R="bash $ROOT/dv/formal/fpv/run_fpv.sh -r $NAME"
$R -m prove -d 8 csr_blk
$R -m prove -d 1 pmp_ref
$R -m bmc -d 1 -D PMP_TOR4G_EXAMPLE -D NO_P01 -D NO_P03 pmp_ref
$R -m prove -d 8 lockstep_cmp
$R -m prove -d 1 ecc_codec
n=$(wc -l < "$OUT/summary.tsv" 2>/dev/null || echo 0)
bad=$(awk -F'\t' '$5 != "PASS"' "$OUT/summary.tsv" 2>/dev/null | wc -l)
echo "[fpv-gate] $((n - bad))/$n PASS ($OUT/summary.tsv)"
[ "$n" -eq 5 ] && [ "$bad" -eq 0 ]

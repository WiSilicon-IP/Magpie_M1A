#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# run_fault_nightly.sh [work] — long fault / speculation regression (nightly or before a release).
#   1. speculation x event coverage over every suite, four stimulus settings:
#        base     real predictor                       (what the normal regression covers)
#        chaos7   forced predictions ~1/7 cycles
#        storm5   forced predictions ~1/5 + debug halt/step storm ~1/150 (+ irq storm suite)
#        flip11   inverted predictions ~1/11 + debug storm ~1/400
#   2. directed speculation tests + targeted-misprediction sweep (dv/cpu/fault/directed/run.sh)
#   3. targeted-misprediction sweeps of self-checking legacy tests (LEGACY_SWEEP list)
#   4. fault-injection campaign, nightly profile (~3,000 runs: 1,500 SEU pairs LS0/LS1,
#      shadow / checker SEU, every stuck-at target x 0/1, latent, 400 ECC, bus stall/error)
#   5. merged coverage report -> <work>/spec_cov.json / spec_cov.txt, FI -> <work>/fi/fi_summary.json
# Runs serially behind magpie_throttle (CPU < 70 %); about 3-4 h on EDA_Server.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd); cd "$ROOT"
source flow/lib/env.sh >/dev/null
W=$(readlink -m "${1:-$ROOT/build/sim/fault_nightly}"); mkdir -p "$W"
LEGACY_SWEEP=${LEGACY_SWEEP:-"rv32a_directed tgl_amo_addr mem2_atomic amo_resv pmp_directed csr_fwd through_trap trap_interrupt muldiv_hazard"}
log() { echo "[$(date +%H:%M)] $*" | tee -a "$W/nightly.txt"; }
: > "$W/nightly.txt"
for cfg in "base 0 0 0" "chaos7 7 0 0" "storm5 5 0 150" "flip11 11 1 400"; do
  set -- $cfg
  log "coverage $1"
  BP_CHAOS=$2 BP_CHAOS_MODE=$3 DBG_STORM=$4 RDV_SEEDS=${RDV_SEEDS:-10} bash dv/cpu/fault/run_spec_cov.sh "$W/spec_$1" > "$W/spec_$1.out" 2>&1
  sed "s/^/    /" "$W/spec_$1/status.txt" >> "$W/nightly.txt"
done
log "formal-seeded replays"
bash dv/cpu/fault/xreplay/run.sh "$W/xreplay" > "$W/xreplay.out" 2>&1; tail -1 "$W/xreplay.out" >> "$W/nightly.txt"
log "directed + sweep"
bash dv/cpu/fault/directed/run.sh "$W/directed" > "$W/directed.out" 2>&1; sed "s/^/    /" "$W/directed.out" | grep -E "\[(real|never|sweep)\]" >> "$W/nightly.txt"
for t in $LEGACY_SWEEP; do
  log "legacy sweep $t"
  bash dv/cpu/fault/mispredict_sweep.sh "$t" "$W/sweep/$t" > "$W/sweep/$t.out" 2>&1; tail -1 "$W/sweep/$t.out" >> "$W/nightly.txt"
done
log "fault injection (nightly profile)"
/usr/bin/python3.12 dv/cpu/fault/run_fi.py "$W/fi" --profile nightly --jobs 4 > "$W/fi.log" 2>&1; log "fi rc=$?"
/usr/bin/python3.12 dv/cpu/cov/spec_cov_report.py -o "$W/spec_cov.json" \
  "base=$W/spec_base/*.tsv" "chaos7=$W/spec_chaos7/*.tsv" "storm5=$W/spec_storm5/*.tsv" "flip11=$W/spec_flip11/*.tsv" \
  "directed=$W/directed/spec_cross_cov.tsv" "formal_seeded=$W/xreplay/xreplay.tsv" > "$W/spec_cov.txt" 2>&1
head -3 "$W/spec_cov.txt" >> "$W/nightly.txt"
log "done"

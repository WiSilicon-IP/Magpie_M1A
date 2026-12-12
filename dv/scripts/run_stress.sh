#!/usr/bin/env bash
# Memory-port stress for m1a3: the lockstep (random + directed) and riscv-dv sets with the simulator wrapped so
# that every run gets random data-grant denials and response delays on both ports.
#   run_stress.sh <work> [deny%=30] [dlat_max=3] [ilat_max=2] [rvdv_seeds=20]
set -uo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)   # repo root (works in any worktree)
W=$(realpath -m "${1:?work}"); DENY=${2:-30}; DLAT=${3:-3}; ILAT=${4:-2}; RS=${5:-20}; mkdir -p "$W"
cd "$ROOT" && source flow/lib/env.sh >/dev/null 2>&1; export PATH=/opt/riscv/bin:$PATH
wrap() {   # wrap <real simv> <wrapper path>: stress plusargs first (the first match wins in $value$plusargs)
  printf '#!/usr/bin/env bash\nexec %s +DGNT_DENY=%s +DLAT_MIN=0 +DLAT_MAX=%s +ILAT_MAX=%s "$@"\n' "$1" "$DENY" "$DLAT" "$ILAT" > "$2"; chmod +x "$2"; }
# lockstep set
bash dv/scripts/build_lockstep.sh "$W/ls" > "$W/ls_build.log" 2>&1 || exit 2
mv "$W/ls/simv_directed" "$W/ls/simv_directed.real"; wrap "$W/ls/simv_directed.real" "$W/ls/simv_directed"
ln -sfn simv_directed.daidir "$W/ls/simv_directed.real.daidir"   # a VCS simv looks for <its name>.daidir
rm -f "$W/ls/simv_random"; ln -s simv_directed "$W/ls/simv_random"
python3.12 dv/scripts/run_lockstep.py "$W/ls" --jobs 2 > "$W/ls.txt" 2>&1; rc1=$?
# riscv-dv set: build through run_riscvdv.sh with 0 seeds, then wrap and run the campaign
mkdir -p "$W/rv/rvdv"
export RISCVDV_SOURCE=${RISCVDV_SOURCE_M1A:-$HOME/project/tools/src/riscv-dv} RISCVDV_WORK=$W/rv/rvdv RISCVDV_REPORT=$W/rv/rvdv_report
python3.12 dv/cpu/regress/riscvdv/setup.py > "$W/rv_setup.log" 2>&1
( vcs -full64 -sverilog -q -timescale=1ns/1ns -f rtl/core.f dv/cpu/tb_m1a3_riscvdv.sv -top tb_m1a3_riscvdv \
    -Mdir="$W/rv/rvdv/csrc" -o "$W/rv/rvdv/simv.real" -l "$W/rv_build.log" ) || exit 2
wrap "$W/rv/rvdv/simv.real" "$W/rv/rvdv/simv"
python3.12 dv/cpu/regress/riscvdv/campaign.py --seeds "$RS" --jobs 2 --start-seed 2026091001 --all-seeds > "$W/rv.txt" 2>&1; rc2=$?
tail -1 "$W/ls.txt"
python3.12 -c "import json;d=json.load(open('$W/rv/rvdv_report/summary.json'));print('riscvdv stress',d['status'],'matched',d['total_matched_retired'],'div',d['divergences'],'errors',d['errors'],'seeds',len(d['seeds']))"
exit $(( rc1 || rc2 ))

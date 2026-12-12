#!/usr/bin/env bash
# run_riscvdv_irq.sh <work> [seeds=160] [jobs=3] [start-seed=2026090001] [--all]
# The upstream campaign stops on a failing batch or when its coverage targets are met.
set -eo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
WORK=$(realpath -m "${1:?work directory required}")
SEEDS=${2:-160}
JOBS=${3:-3}
START_SEED=${4:-2026090001}
case "$WORK/" in
    "$HOME"/project/.codex-tmp/*|"$ROOT"/.skill/out/*) ;;
    *) echo "work must be under the project .codex-tmp or m1a3" >&2; exit 2 ;;
esac
case "$JOBS" in
    1|2|3) ;;
    *) echo "jobs must be 1..3" >&2; exit 2 ;;
esac

export RISCVDV_WORK=$(realpath -m "$WORK/rvdv")
export RISCVDV_REPORT=$(realpath -m "$WORK/rvdv_report")
export TMPDIR=$(realpath -m "$WORK/tmp")
for path in "$RISCVDV_WORK" "$RISCVDV_REPORT" "$TMPDIR"; do
    case "$path/" in
        "$WORK/"*) ;;
        *) echo "output path escapes work directory: $path" >&2; exit 2 ;;
    esac
done
mkdir -p "$RISCVDV_WORK" "$RISCVDV_REPORT" "$TMPDIR"
export PYTHONDONTWRITEBYTECODE=1
source "$ROOT/flow/lib/env.sh"
export RISCVDV_SOURCE=${RISCVDV_SOURCE_M1A:-$HOME/project/tools/src/riscv-dv}

cd "$RISCVDV_WORK"
RISCVDV_FLOW=$ROOT/dv/cpu/regress/riscvdv
python3.12 "$RISCVDV_FLOW/setup.py" > setup.log 2>&1
# VCS runs in the work directory. Rebase the m1a3-relative filelist for that cwd.
sed -e "s|^+incdir+rtl$|+incdir+$ROOT/rtl|" \
    -e "s|^rtl/|$ROOT/rtl/|" "$ROOT/rtl/core.f" > rtl.f
vcs -full64 -sverilog -q -timescale=1ns/1ns -f rtl.f \
    "$ROOT/dv/cpu/tb_m1a3_riscvdv_irq.sv" -top tb_m1a3_riscvdv_irq \
    -o simv_irq > build.log 2>&1

rc=0
if [[ ${5:-} == --all ]]; then
    # Keep the upstream per-seed checks and run every requested seed.
    PYTHONPATH="$RISCVDV_FLOW${PYTHONPATH:+:$PYTHONPATH}" \
        python3.12 - "$SEEDS" "$JOBS" "$START_SEED" <<'PYTHON' | tee "$RISCVDV_REPORT/campaign.log" || rc=$?
from concurrent.futures import ThreadPoolExecutor
import json
import sys

from campaign_irq import run_seed, runner

count, jobs, start = map(int, sys.argv[1:])
if count < 1:
    sys.exit("seed count must be positive")
with ThreadPoolExecutor(max_workers=jobs) as pool:
    rows = []
    for row in pool.map(run_seed, range(start, start + count)):
        rows.append(row)
        print(json.dumps(row), flush=True)
(runner.WORK / "irq_runs" / "summary.json").write_text(
    json.dumps({"seeds": rows}, indent=2) + "\n")
sys.exit(any(row["status"] != "PASS" for row in rows))
PYTHON
else
    python3.12 "$RISCVDV_FLOW/campaign_irq.py" --seeds "$SEEDS" --jobs "$JOBS" \
        --start-seed "$START_SEED" | tee "$RISCVDV_REPORT/campaign.log" || rc=$?
fi
if [[ -f irq_runs/summary.json ]]; then
    cp irq_runs/summary.json "$RISCVDV_REPORT/summary.json"
fi
exit "$rc"

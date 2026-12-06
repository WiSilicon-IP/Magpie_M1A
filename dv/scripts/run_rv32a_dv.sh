#!/usr/bin/env bash
# run_rv32a_dv.sh <new work directory> [sync|stress|irq] [seeds=40] [jobs=3] [start-seed]
set -eo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
WORK=$(realpath -m "${1:?work directory required}")
case "$WORK/" in
    "$ROOT"/.skill/out/codex/task9/*|"$HOME"/project/.codex-tmp/*) ;;
    *) echo "work must be below task9 or .codex-tmp" >&2; exit 2 ;;
esac
mkdir -p "$(dirname "$WORK")"
mkdir "$WORK"
mkdir "$WORK/tmp"
export TMPDIR="$WORK/tmp" TMP="$WORK/tmp" TEMP="$WORK/tmp"
export PYTHONDONTWRITEBYTECODE=1 RISCVDV_WORK="$WORK"
export RISCVDV_SOURCE="${RISCVDV_SOURCE:-$HOME/project/tools/src/riscv-dv}"
source "$ROOT/flow/lib/env.sh"
export PATH=/opt/riscv/bin:$PATH
cd "$WORK"
shift
exec python3.12 "$ROOT/dv/scripts/run_rv32a_dv.py" "$@"

#!/usr/bin/env bash
# m1a3 debug smoke test (tb_m1a3_debug.sv + debug_smoke.S), DLAT 0 and 2.
#   run_debug_smoke.sh <work>
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P)
W=$(realpath -m "${1:?work}"); mkdir -p "$W"
cd "$ROOT" && source flow/lib/env.sh >/dev/null 2>&1; export PATH=/opt/riscv/bin:$PATH
D=$ROOT/dv/cpu/debug
riscv64-unknown-elf-gcc -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostdlib -nostartfiles -Wl,-Ttext=0 \
    -o "$W/prog.elf" "$D/debug_smoke.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 "$W/prog.elf" "$W/prog.hex"
sym() { riscv64-unknown-elf-nm "$W/prog.elf" | awk -v s="$1" '$3 == s {print $1}'; }
ARGS=(+LOOP=$(sym loop) +BRK=$(sym brk) +LDTEST=$(sym ldtest) +WFILOOP=$(sym wfiloop) +DATA=$(sym data))
( cd "$ROOT" && vcs -full64 -sverilog -q -timescale=1ns/1ns -f rtl/core.f "$D/tb_m1a3_debug.sv" \
    -top tb_m1a3_debug -Mdir="$W/csrc" -o "$W/simv" -l "$W/build.log" )
rc=0
for dl in 0 2; do
    ( cd "$W" && ./simv +vcs+lic+wait +DLAT=$dl "${ARGS[@]}" > "$W/sim_dlat$dl.log" 2>&1 ) || true
    grep -E '^(FAIL|PASS)' "$W/sim_dlat$dl.log" || { echo "FAIL dlat=$dl: no result"; rc=1; }
    grep -q '^PASS debug smoke' "$W/sim_dlat$dl.log" || rc=1
done
exit $rc

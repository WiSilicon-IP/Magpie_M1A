#!/usr/bin/env bash
# m1a3 NMI directed test.  run_nmi.sh <work>
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P)   # repo root (works in any worktree)
W=$(realpath -m "${1:?work}"); mkdir -p "$W"
cd "$ROOT" && source flow/lib/env.sh >/dev/null 2>&1; export PATH=/opt/riscv/bin:$PATH
D=$ROOT/dv/cpu/nmi
riscv64-unknown-elf-gcc -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostdlib -nostartfiles -Wl,-Ttext=0 -o "$W/prog.elf" "$D/nmi_test.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 "$W/prog.elf" "$W/prog.hex"
sym() { riscv64-unknown-elf-nm "$W/prog.elf" | awk -v s="$1" '$3 == s {print $1}'; }
rc=0
for mode in plain gated; do
    def=(); [ $mode = gated ] && def=(+define+NMI_GATED "$ROOT/soc/rtl/soc_icg.v")
    ( cd "$ROOT" && vcs -full64 -sverilog -q -timescale=1ns/1ns -f rtl/core.f "${def[@]}" "$D/tb_m1a3_nmi.sv" \
        -top tb_m1a3_nmi -Mdir="$W/csrc_$mode" -o "$W/simv_$mode" -l "$W/build_$mode.log" )
    ( cd "$W" && ./simv_$mode +vcs+lic+wait +HANDLER=$(sym handler) +WFI=$(sym wfi_phase) > sim_$mode.log 2>&1 ) || true
    echo "== $mode"; grep -E '^(NMI|FAIL|PASS)' "$W/sim_$mode.log"
    grep -q '^PASS nmi test' "$W/sim_$mode.log" || rc=1
done
exit $rc

#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
cd "$WORK"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/p17_core_trap"
trap 'echo "LEGACY_TEST FAIL p17_core_trap line $LINENO"' ERR
for target in firmware firmware_spike; do
  riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$SRC/${target}.lds",--strip-debug -o "$target.elf" "$SRC/firmware.S"
done
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
ALU_PC=$(riscv64-unknown-elf-nm firmware.elf | awk '$3 == "p17_irq_alu" { print "32\x27h" $1 }')
LOAD_PC=$(riscv64-unknown-elf-nm firmware.elf | awk '$3 == "p17_irq_loaduse" { print "32\x27h" $1 }')
DONE_PC=$(riscv64-unknown-elf-nm firmware.elf | awk '$3 == "data_area" { print "0x" $1 }')
DONE_PC=$((DONE_PC + 28))
test -n "$ALU_PC" && test -n "$LOAD_PC"
vcs +define+P17_DONE_ADDR="$DONE_PC" +define+P17_IRQ_ALU_PC="$ALU_PC" +define+P17_IRQ_LOADUSE_PC="$LOAD_PC" -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb_directed_lockstep.v" -top tb_directed_lockstep -o "$WORK/simv" > build.log 2>&1
./simv ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:' sim.log
! grep -q 'FAIL:' sim.log
python3.12 "$SRC/check.py" | tee check.log
grep -q "^PASS:" check.log
echo "LEGACY_TEST PASS p17_core_trap"

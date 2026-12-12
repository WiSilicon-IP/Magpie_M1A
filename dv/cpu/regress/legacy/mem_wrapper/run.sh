#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
source "$MAGPIE_ROOT/flow/lib/env.sh"
D="$(cd "$(dirname "$0")" && pwd)"
cd "$WORK"
trap 'echo "LEGACY_TEST FAIL mem_wrapper execution"' ERR
python3.12 "$D/gate_checks.py"
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware.lds",--strip-debug -o firmware.elf "$D/firmware.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_equiv $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$D/tb_equiv.v" -o "$WORK/simv" > build.log 2>&1
ref=''
for cfg in '0 0' '1 0' '0 1' '1 1' '3 3' '9 9' '9 3' '3 9' '9 0' '0 9'; do
 read -r im dm <<< "$cfg"
 magpie_throttle
 "$WORK/simv" ${SIM_EXTRA:-} +imode="$im" +dmode="$dm" | tee "sim_${im}_${dm}.log"
 grep -q '^OK ' "sim_${im}_${dm}.log"
 ! grep -q 'FAIL' "sim_${im}_${dm}.log"
 dw=$(grep -oE 'DWRITES[^:]*: [0-9]+' "sim_${im}_${dm}.log" | grep -oE '[0-9]+$')
 [[ -n "$dw" ]]
 if [[ -z "$ref" ]]; then ref="$dw"; fi
 [[ "$dw" == "$ref" ]]
done
echo "SUMMARY 10/10 wait configs pass; D-writes=$ref constant across modes"
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware.lds",--strip-debug -o firmware_misalign.elf "$D/firmware_misalign.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware_misalign.elf firmware_misalign.hex
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware_spike.lds",--strip-debug -o firmware_spike.elf "$D/firmware.S"
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_mem_wrapper $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$D/tb_mem_wrapper.v" -o "$WORK/simv_mem" > build_mem.log 2>&1
magpie_throttle
"$WORK/simv_mem" ${SIM_EXTRA:-} | tee sim_mem.log
grep -q '^PASS: mem_wrapper TB gate A/B/C/D complete' sim_mem.log
! grep -q 'FAIL:' sim_mem.log
magpie_throttle
python3.12 "$D/mem_wrapper_lockstep.py" | tee lockstep.log
grep -q '^PASS:' lockstep.log
echo "LEGACY_TEST PASS mem_wrapper"

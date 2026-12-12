#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/msip_directed"
mkdir -p "$WORK"
cd "$WORK"
trap 'rc=$?; if (( rc != 0 )); then echo "LEGACY_TEST FAIL msip_directed exit_$rc"; fi' EXIT
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$SRC/firmware.lds",--strip-debug -o firmware.elf "$SRC/firmware.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
riscv64-unknown-elf-objdump -d firmware.elf > firmware.disasm
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$SRC/firmware_spike.lds",--strip-debug -o firmware_spike.elf "$SRC/firmware.S"
vcs -full64 -sverilog -timescale=1ns/1ns "+incdir+$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_msip_directed $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb_msip_directed.v" -o "$WORK/simv"
"$WORK/simv" ${SIM_EXTRA:-} | tee sim.log
grep -q "^PASS:" sim.log
! grep -q "FAIL:" sim.log
python3.12 "$SRC/msip_directed.py" | tee checker.log
grep -q "^PASS:" checker.log
echo "LEGACY_TEST PASS msip_directed"

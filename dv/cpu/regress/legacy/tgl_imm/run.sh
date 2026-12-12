#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
trap 'echo "LEGACY_TEST FAIL tgl_imm command failed"' ERR
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${MAGPIE_ROOT:?}" "${WORK:?}"
cd "$WORK"
riscv64-unknown-elf-gcc -Os -march=rv32imac_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$DIR/firmware.lds",--strip-debug,--no-relax -o firmware.elf "$DIR/firmware.S"
riscv64-unknown-elf-gcc -Os -march=rv32imac_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$DIR/firmware_spike.lds",--strip-debug,--no-relax -o firmware_spike.elf "$DIR/firmware.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_tgl_imm -o "$WORK/simv" $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$DIR/tb_tgl_imm.v" > compile.log 2>&1
"$WORK/simv" ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS: expanded directed' sim.log
python3.12 "$DIR/check.py"
! grep -Eq 'FAIL|Error|ERROR|Fatal|\$error' sim.log
echo "LEGACY_TEST PASS tgl_imm"

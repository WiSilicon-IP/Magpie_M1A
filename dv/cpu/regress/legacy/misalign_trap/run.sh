#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
cd "$WORK"
trap 'echo "LEGACY_TEST FAIL misalign_trap execution"' ERR
cp "$D/firmware_spike.lds" .
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware.lds",--strip-debug -o firmware.elf "$D/firmware.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_misalign_trap $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$D/tb_misalign_trap.v" -o "$WORK/simv" > build.log 2>&1
"$WORK/simv" ${SIM_EXTRA:-} | tee sim.log
grep -q 'PASS: misalign trap observed 3 precise traps' sim.log
grep -q 'MARK aligned_byte_no_trap' sim.log
! grep -q 'FAIL:' sim.log
python3.12 "$D/gate_checks.py"
python3.12 "$D/spike_misalign.py" | tee spike_misalign.log
grep -q '^PASS: Spike trap-on-misaligned' spike_misalign.log
echo "LEGACY_TEST PASS misalign_trap"

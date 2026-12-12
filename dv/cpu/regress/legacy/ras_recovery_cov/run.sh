#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
cd "$WORK"
trap 'echo "LEGACY_TEST FAIL ras_recovery_cov execution"' ERR
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware.lds",--strip-debug -o firmware.elf "$D/firmware.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_ras_recovery_coverage $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$D/tb_ras_recovery_coverage.v" -o "$WORK/simv" > build.log 2>&1
"$WORK/simv" ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS: directed' sim.log
! grep -q 'FAIL:' sim.log
echo "LEGACY_TEST PASS ras_recovery_cov"

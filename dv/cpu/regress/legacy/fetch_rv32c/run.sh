#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
cd "$WORK"
trap 'echo "LEGACY_TEST FAIL fetch_rv32c execution"' ERR
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -DDELAY_ITER=200 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware.lds",--strip-debug -o firmware.elf "$D/firmware.S" "$D/firmware.c"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
riscv64-unknown-elf-objdump -d firmware.elf > firmware.disasm
python3.12 "$D/gate_checks.py"
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_core $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$D/system_pynq.v" "$D/tb_core.v" -o "$WORK/simv" > build.log 2>&1
"$WORK/simv" ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:.*LED transitions' sim.log
grep -q '>>> IRQ reset' sim.log
! grep -q 'FAIL:' sim.log
echo "LEGACY_TEST PASS fetch_rv32c"

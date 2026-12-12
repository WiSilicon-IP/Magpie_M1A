#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
cd "$WORK"
trap 'echo "LEGACY_TEST FAIL stall_xboundary execution"' ERR
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware.lds",--strip-debug -o firmware.elf "$D/firmware.S"
riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$D/firmware_spike.lds",--strip-debug -o firmware_spike.elf "$D/firmware.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
riscv64-unknown-elf-objdump -d firmware.elf > firmware.disasm
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_spike_lockstep $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$D/tb_spike_lockstep.v" -o "$WORK/simv" > build.log 2>&1
"$WORK/simv" ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:' sim.log
! grep -q 'FAIL:' sim.log
python3.12 "$D/spike_lockstep.py" | tee lockstep.log
grep -q '^PASS:' lockstep.log

python3.12 "$D/gate_checks.py"
echo "LEGACY_TEST PASS stall_xboundary"

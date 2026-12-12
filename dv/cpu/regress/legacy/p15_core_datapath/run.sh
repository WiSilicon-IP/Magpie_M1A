#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
cd "$WORK"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/p15_core_datapath"
trap 'echo "LEGACY_TEST FAIL p15_core_datapath line $LINENO"' ERR
for target in firmware firmware_spike; do
  riscv64-unknown-elf-gcc -Os -march=rv32imc_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$SRC/${target}.lds",--strip-debug -o "$target.elf" "$SRC/firmware.S"
done
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb_directed_lockstep.v" -top tb_directed_lockstep -o "$WORK/simv" > build.log 2>&1
./simv ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:' sim.log
! grep -q 'FAIL:' sim.log
python3.12 "$SRC/check.py" | tee check.log
grep -q "^PASS:" check.log
test "$(($(wc -l < dut_commit.trace) - 1))" -ge 100
echo "LEGACY_TEST PASS p15_core_datapath"

#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
source "$MAGPIE_ROOT/flow/lib/env.sh"
: "${MAGPIE_ROOT:?}" "${WORK:?}"
cd "$WORK"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/a2_zb_zicond"
trap 'echo "LEGACY_TEST FAIL a2_zb_zicond line $LINENO"' ERR
for target in firmware firmware_spike; do
  riscv64-unknown-elf-gcc -Os -march=rv32imc_zba_zbb_zbs_zicond_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$SRC/${target}.lds",--strip-debug -o "$target.elf" "$SRC/firmware.S"
done
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb_a2_zb.v" -top tb_a2_zb -o "$WORK/simv" > build.log 2>&1
magpie_throttle
./simv ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:' sim.log
! grep -q 'FAIL:' sim.log
magpie_throttle
python3.12 "$SRC/check.py" | tee check.log
grep -q "^PASS:" check.log
riscv64-unknown-elf-gcc -Os -march=rv32imc_zba_zbb_zbs_zicond_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$SRC/firmware.lds",--strip-debug -o illegal.elf "$SRC/firmware_illegal.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 illegal.elf firmware.hex
ILLEGAL_SIM_EXTRA=${SIM_EXTRA:-}
if [[ -n "$ILLEGAL_SIM_EXTRA" ]]; then ILLEGAL_SIM_EXTRA="${ILLEGAL_SIM_EXTRA% -cm_name *} -cm_name a2_illegal"; fi
magpie_throttle
./simv $ILLEGAL_SIM_EXTRA | tee illegal_sim.log
grep -q '^PASS:' illegal_sim.log
! grep -q 'FAIL:' illegal_sim.log
grep -q ',27,00000004$' dut_commit.trace
grep -q ',27,00000006$' dut_commit.trace
grep -q ',20,0000000e$' dut_commit.trace
grep -q ',22,0000000e$' dut_commit.trace
echo "LEGACY_TEST PASS a2_zb_zicond"

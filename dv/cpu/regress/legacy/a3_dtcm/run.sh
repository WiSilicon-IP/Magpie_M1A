#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
cd "$WORK"
SRC="$MAGPIE_ROOT/dv/cpu/regress/legacy/a3_dtcm"
trap 'echo "LEGACY_TEST FAIL a3_dtcm line $LINENO"' ERR
for target in firmware firmware_spike; do
  riscv64-unknown-elf-gcc -Os -march=rv32imc_zba_zbb_zbs_zicond_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$SRC/${target}.lds",--strip-debug -o "$target.elf" "$SRC/firmware.S"
done
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb_a3_dtcm.v" -top tb_a3_dtcm -o "$WORK/simv" > build.log 2>&1
./simv ${SIM_EXTRA:-} | tee sim.log
grep -q '^PASS:' sim.log
! grep -q 'FAIL:' sim.log
python3.12 "$SRC/check.py" | tee check.log
grep -q "^PASS:" check.log
UNIT_VCS_EXTRA=${VCS_EXTRA:-}
if [[ -n "$UNIT_VCS_EXTRA" ]]; then UNIT_VCS_EXTRA=$(printf "%s\n" "$UNIT_VCS_EXTRA" | sed "s|-cm_dir [^ ]*|-cm_dir $WORK/unit.vdb|"); fi
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" $UNIT_VCS_EXTRA $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$SRC/tb_dtcm_unit.v" -top tb_dtcm_unit -o "$WORK/unit_simv" > unit_build.log 2>&1
./unit_simv ${SIM_EXTRA:-} | tee unit_run.log
grep -q '^PASS:.*64/64 grants' unit_run.log
! grep -q 'FAIL:' unit_run.log
echo "LEGACY_TEST PASS a3_dtcm"

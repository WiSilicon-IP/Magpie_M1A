#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
trap 'echo "LEGACY_TEST FAIL cnd_e_pmp_fetch command failed"' ERR
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${MAGPIE_ROOT:?}" "${WORK:?}"
mkdir -p "$WORK"
cd "$WORK"
riscv64-unknown-elf-gcc -Os -march=rv32imac_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib -ffreestanding -Wl,-Bstatic,-T,"$DIR/firmware.lds",--strip-debug,--no-relax -o firmware.elf "$DIR/firmware.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" ${VCS_EXTRA:-} -top tb_mem2_pmp -o "$WORK/simv" $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh")  "$DIR/tb_mem2_pmp.v" > compile.log 2>&1
"$WORK/simv" +vcs+lic+wait ${SIM_EXTRA:-} | tee sim.log
if grep -Eq 'FAIL|Error|ERROR|Fatal|\$error' sim.log || ! grep -q '^PASS: PMP directed X/R/W/TOR/NA4/NAPOT priority AMO' sim.log; then
  echo "LEGACY_TEST FAIL cnd_e_pmp_fetch simulation"
  exit 1
fi
echo "LEGACY_TEST PASS cnd_e_pmp_fetch"

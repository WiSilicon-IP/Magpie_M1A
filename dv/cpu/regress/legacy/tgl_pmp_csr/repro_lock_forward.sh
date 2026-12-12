#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
: "${MAGPIE_ROOT:?}" "${WORK:?}"
cd "$WORK"
riscv64-unknown-elf-gcc -Os -march=rv32imac_zicsr_zifencei -mabi=ilp32 -nostdlib -nostartfiles -Wl,-T,"$D/firmware.lds",--no-relax -o firmware.elf "$D/repro_lock_forward.S"
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 firmware.elf firmware.hex
vcs -full64 -sverilog -timescale=1ns/1ns +incdir+"$MAGPIE_ROOT/rtl" -top tb_tgl_pmp_csr -o "$WORK/simv" $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") "$D/tb_tgl_pmp_csr.v" > compile.log 2>&1
./simv | tee sim.log

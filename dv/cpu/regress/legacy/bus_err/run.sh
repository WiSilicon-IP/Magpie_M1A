#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# bus_err: precise access faults from bus error responses (HSR-CPU-05, R10).
set -euo pipefail
: "${MAGPIE_ROOT:?}" "${WORK:?}"
source "$MAGPIE_ROOT/flow/lib/env.sh"
T="$MAGPIE_ROOT/dv/cpu/regress/legacy/bus_err"
mkdir -p "$WORK"; cd "$WORK"
RTL=$(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh")
GCC="riscv64-unknown-elf-gcc -mabi=ilp32 -nostdlib -nostartfiles -Wl,-Ttext=0 -Wl,--no-relax"
V="vcs -full64 -sverilog -timescale=1ns/1ps +vcs+lic+wait +incdir+$MAGPIE_ROOT/rtl ${VCS_EXTRA:-} -top tb $RTL $T/tb.v"
sym() { riscv64-unknown-elf-nm "$1" | awk -v s="$2" '$3==s{print $1}'; }
args() { echo "+A1=$(sym $1 $2) +A2=$(sym $1 $3) +A3=$(sym $1 $4) +A4=$(sym $1 $5) +A_DONE=$(sym $1 done)"; }
$GCC -march=rv32imc_zicsr  -o prog.elf   "$T/prog.S"
$GCC -march=rv32ima_zicsr  -o prog_a.elf "$T/prog_a.S"
magpie_throttle
$V -o simv_on                       > vcs_on.log  2>&1
$V +define+BUS_ERR_OFF -o simv_off  > vcs_off.log 2>&1
$V +define+BUS_ERR_AMO -o simv_amo  > vcs_amo.log 2>&1
: > sim.log
A=$(args prog.elf ld1 st1 ld2 st2); AA=$(args prog_a.elf a1 a2 a3 a4)
for w in "0 0" "1 0" "0 1" "2 3" "3 1"; do
  set -- $w
  magpie_throttle
  riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 prog.elf prog.hex
  ./simv_on  +vcs+lic+wait +IW=$1 +DW=$2 $A ${SIM_EXTRA:-} | tee -a sim.log
  riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 prog_a.elf prog.hex
  ./simv_amo +vcs+lic+wait +IW=$1 +DW=$2 $AA ${SIM_EXTRA:-} | tee -a sim.log
done
riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 prog.elf prog.hex
./simv_off +vcs+lic+wait $A | tee -a sim.log
if [ "$(grep -c '^LEGACY_TEST PASS bus_err' sim.log)" != 11 ] || grep -q 'LEGACY_TEST FAIL\|MISMATCH\|Fatal' sim.log; then
  echo "LEGACY_TEST FAIL bus_err"; exit 1
fi
echo "LEGACY_TEST PASS bus_err"

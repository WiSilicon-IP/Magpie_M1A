#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# build_fw.sh CLK_HZ OUTDIR [example ...]
# Build sw/examples for an FPGA board: SOC_CLK_HZ=CLK_HZ, console 115200 8N1,
# PASS/FAIL reporting from sw/board/board_exit.c (UART line + GPIO 28/29 LED).
# Per example in OUTDIR/<ex>/: <ex>.elf .bin .hex .lst, rom.b0..b3 (synthesis
# init), rom.mem (updatemem). Default: every example in sw/examples.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
HZ=$1; OUT=$(mkdir -p "$2" && cd "$2" && pwd); shift 2
export PATH=/opt/riscv/bin:$PATH
CROSS=riscv64-unknown-elf-
EX=("$@")
[ ${#EX[@]} -eq 0 ] && read -r -a EX <<< "$(make -s -C "$ROOT/sw" list)"

ARCH="-march=rv32imc_zicsr_zba_zbb_zbs_zicond -mabi=ilp32"
INC="-I$ROOT/sw/bsp/include -I$ROOT/sw/hal/include"
for ip in uart gpio timer wdt spi i2c can; do INC="$INC -I$ROOT/ip/periph/apb_$ip/sw"; done
mkdir -p "$OUT/board"
for ex in "${EX[@]}"; do
  obj="$OUT/board/$ex.o"
  ${CROSS}gcc $ARCH -Os -g -std=gnu11 -ffreestanding -Wall -Wextra -Werror $INC \
      -DSOC_CLK_HZ="${HZ}u" -DFW_NAME="\"$ex\"" -c "$ROOT/sw/board/board_exit.c" -o "$obj"
  rm -f "$OUT/$ex/$ex.elf"
  make -s -C "$ROOT/sw" OUT="$OUT" EXAMPLES="$ex" \
      EXTRA_CFLAGS="-DSOC_CLK_HZ=${HZ}u -Wl,--wrap=bsp_sim_pass -Wl,--wrap=bsp_sim_fail -Wl,$obj" \
      >"$OUT/board/$ex.log" 2>&1 || { tail -30 "$OUT/board/$ex.log"; echo "FW BUILD FAILED: $ex"; exit 1; }
  python3 "$ROOT/flow/fpga/scripts/hex2lanes.py" "$OUT/$ex/$ex.hex" "$OUT/$ex/rom"
  printf '%-14s %6d bytes\n' "$ex" "$(stat -c %s "$OUT/$ex/$ex.bin")"
done

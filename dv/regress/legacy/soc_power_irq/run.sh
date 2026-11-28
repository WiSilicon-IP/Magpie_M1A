#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -euo pipefail
T=soc_power_irq
fail() { echo "LEGACY_TEST FAIL $T $1"; exit 1; }
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd)
# Stage the sw tree so the source checkout stays read-only.
mkdir -p "$WORK/sw"
cp -a "$MAGPIE_ROOT/sw/." "$WORK/sw/"
if [[ ! -L "$WORK/ip" && ! -e "$WORK/ip" ]]; then ln -s "$MAGPIE_ROOT/ip" "$WORK/ip"; fi
[[ -f "$WORK/sw/examples/power_irq/main.c" ]] || fail missing_power_irq_example
make -C "$WORK/sw" SIM=1 EXAMPLES=power_irq EXTRA_CFLAGS=-DPOWER_MTIME_LOOP OUT="$WORK/fw" -j2 >"$WORK/fw_build.log" 2>&1 || fail firmware_build
cd "$MAGPIE_ROOT"
vcs -full64 -sverilog -timescale=1ns/1ps ${VCS_EXTRA:-} -f soc/rtl/magpie_soc.f soc/dv/tb_magpie_soc.sv \
 ip/periph/apb_spi/dv/spi_bfm.sv ip/periph/apb_i2c/dv/i2c_bfm.sv sw/sim/trace.sv \
 -top tb_magpie_soc -top sw_trace -Mdir="$WORK/csrc" -o "$WORK/simv" >"$WORK/build.log" 2>&1 || fail soc_build
cp "$WORK/fw/power_irq/power_irq.hex" "$WORK/rom.hex"
# Shared server contract: 45 is the strict 1-minute load ceiling.
export MAGPIE_NPROC=64 MAGPIE_LOAD_FRAC=0.70
. "$MAGPIE_ROOT/tools/env/throttle.sh"
magpie_throttle
(cd "$WORK" && ./simv +vcs+lic+wait +test=power_irq ${SIM_EXTRA:-} >sim.log 2>&1) || fail simulation
if ! grep -q '^RESULT PASS cycles=' "$WORK/sim.log" || grep -q '^RESULT \(FAIL\|TIMEOUT\)' "$WORK/sim.log"; then fail self_check; fi
echo "LEGACY_TEST PASS $T"

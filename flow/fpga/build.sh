#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# Magpie M1A FPGA build driver (Vivado 2025.1, non-project batch mode).
#   flow/fpga/build.sh [-b pynq_z2|zcu104] [-d CLK_DIV] [-f FW_EXAMPLE] bit
#       firmware for all examples + one bitstream with FW_EXAMPLE in ROM
#   flow/fpga/build.sh [-b ...] [-d ...] fw            firmware only
#   flow/fpga/build.sh [-b ...] [-d ...] swap EX...    updatemem: one .bit per example
#   flow/fpga/build.sh [-b ...] [-d ...] all           bit + swap for every example
# Outputs: build/fpga/<board>_<MHz>/ (impl/, fw/, bit/<ex>.bit)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
BOARD=pynq_z2; DIV=; FW=uart_hello
while getopts "b:d:f:" o; do
  case $o in b) BOARD=$OPTARG ;; d) DIV=$OPTARG ;; f) FW=$OPTARG ;; *) exit 2 ;; esac
done
shift $((OPTIND - 1)); STEP=${1:-all}; shift || true

# MAGPIE_FCLK_MHZ overrides the board clock (PS boards: FCLK_CLK0, read by board.tcl; default 40 MHz on
# the PYNQ-Z2 overlay: the M1A v2.0 X-stage data-trigger -> redirect path misses 50 MHz on the -1 part).
VCO=${MAGPIE_FCLK_MHZ:-$(sed -n 's/^set vco_mhz *//p' "$ROOT/flow/fpga/boards/$BOARD/board.tcl")}
# PS boards run from a fixed FCLK (divider 1); PL-only boards default to the MMCM divider 25 (1000 MHz VCO:
# 40 MHz, same reason as above).
if [ -z "$DIV" ]; then
  if grep -q '^set ps_bd *1' "$ROOT/flow/fpga/boards/$BOARD/board.tcl"; then DIV=1; else DIV=25; fi
fi
HZ=$(awk -v v="$VCO" -v d="$DIV" 'BEGIN { printf "%d", v / d * 1e6 + 0.5 }')
OUT="$ROOT/build/fpga/${BOARD}_$((HZ / 1000000))mhz"
mkdir -p "$OUT/bit"
# Vivado 2025.1: either already on PATH, or XILINX_VIVADO_SETTINGS names its settings64.sh.
if ! command -v vivado >/dev/null || ! command -v updatemem >/dev/null; then
  [ -n "${XILINX_VIVADO_SETTINGS:-}" ] || {
    echo "put Vivado 2025.1 on PATH or export XILINX_VIVADO_SETTINGS=<install>/2025.1/Vivado/settings64.sh"; exit 2; }
  set +u; source "$XILINX_VIVADO_SETTINGS"; set -u
fi

# Shared server (keep load < 70 %): flow/lib/throttle.sh waits for load < 0.7 x nproc.
source "$ROOT/flow/lib/throttle.sh"
wait_load() { magpie_throttle; }
do_fw()  { bash "$ROOT/flow/fpga/scripts/build_fw.sh" "$HZ" "$OUT/fw" "$@"; }
do_bit() {
  [ -f "$OUT/fw/$FW/rom.b0" ] || do_fw "$FW"
  local rc=0
  wait_load
  (cd "$OUT" && vivado -mode batch -nojournal -log "$OUT/vivado.log" \
      -source "$ROOT/flow/fpga/scripts/build.tcl" -tclargs "$BOARD" "$OUT/impl" "$OUT/fw/$FW/rom" "$DIV") \
      >"$OUT/vivado.stdout" 2>&1 || rc=$?
  cat "$OUT/impl/summary.txt" 2>/dev/null || tail -30 "$OUT/vivado.stdout"
  cp -f "$OUT/impl/magpie_$BOARD.bit" "$OUT/bit/$FW.bit" 2>/dev/null || true
  cp -f "$OUT/impl/magpie_$BOARD.hwh" "$OUT/bit/$FW.hwh" 2>/dev/null || true
  return $rc
}
do_swap() {
  local ex
  for ex in "$@"; do
    [ -f "$OUT/fw/$ex/rom.mem" ] || do_fw "$ex"
    (cd "$OUT/bit" && updatemem -meminfo "$OUT/impl/rom.mmi" -data "$OUT/fw/$ex/rom.mem" -proc magpie_rom \
        -bit "$OUT/impl/magpie_$BOARD.bit" -out "$OUT/bit/$ex.bit" -force) >"$OUT/bit/$ex.updatemem.log" 2>&1 \
      || { tail -20 "$OUT/bit/$ex.updatemem.log"; echo "UPDATEMEM FAILED: $ex"; return 1; }
    # PYNQ overlays need <name>.hwh next to <name>.bit
    if [ -f "$OUT/impl/magpie_$BOARD.hwh" ]; then cp -f "$OUT/impl/magpie_$BOARD.hwh" "$OUT/bit/$ex.hwh"; fi
    echo "bit/$ex.bit"
  done
}
case $STEP in
  fw)   do_fw "$@" ;;
  bit)  do_bit ;;
  swap) do_swap "$@" ;;
  all)  do_fw; do_bit; read -r -a EX <<< "$(make -s -C "$ROOT/sw" list)"; do_swap "${EX[@]}" ;;
  *)    echo "unknown step $STEP"; exit 2 ;;
esac

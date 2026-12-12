#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# Package the PYNQ-Z2 overlays and (optionally) run them on a board over the network.
#   flow/fpga/pynq/deploy.sh package                 -> build/fpga/magpie_pynq.tar.gz (+ folder)
#   flow/fpga/pynq/deploy.sh run <board-ip> [ex ...]  -> scp to ~/magpie_pynq on the board, run, fetch log
# Needs `flow/fpga/build.sh -b pynq_z2_ps all` first. `run` logs in as xilinx with an
# SSH key and uses `sudo -n` on the board (passwordless sudo set up once by the user).
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
# MAGPIE_FPGA_BIT_DIR overrides the bitstream directory (e.g. .../pynq_z2_ps_50mhz_v2/bit for M1A v2.0)
SRC="${MAGPIE_FPGA_BIT_DIR:-$ROOT/build/fpga/pynq_z2_ps_50mhz/bit}"
PKG="$ROOT/build/fpga/magpie_pynq"
STEP=${1:-package}; shift || true

package() {
  ls "$SRC"/*.bit >/dev/null
  rm -rf "$PKG"; mkdir -p "$PKG/bit"
  for b in "$SRC"/*.bit; do
    ex=$(basename "$b" .bit)
    cp "$b" "$PKG/bit/"; cp "$SRC/$ex.hwh" "$PKG/bit/"
  done
  cp "$ROOT/flow/fpga/pynq/magpie_run.py" "$ROOT/flow/fpga/pynq/run.sh" "$PKG/"
  (cd "$PKG/.." && tar czf magpie_pynq.tar.gz magpie_pynq)
  echo "$PKG ($(ls "$PKG/bit"/*.bit | wc -l) examples), $(du -h "$PKG.tar.gz" | cut -f1) tarball"
}

case $STEP in
  package) package ;;
  run)
    IP=$1; shift
    package
    SSH="ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 xilinx@$IP"
    scp -o StrictHostKeyChecking=accept-new -q "$PKG.tar.gz" "xilinx@$IP:/home/xilinx/"
    $SSH "cd /home/xilinx && rm -rf magpie_pynq && tar xzf magpie_pynq.tar.gz"
    # pynq needs root and the PYNQ venv. Non-interactive: needs key login and
    # passwordless sudo for xilinx on the board (see the bring-up doc).
    $SSH "/home/xilinx/magpie_pynq/run.sh $*" \
      | tee "$ROOT/build/fpga/magpie_pynq_run.log"
    ;;
  *) echo "usage: $0 package | run <ip> [ex ...]"; exit 2 ;;
esac

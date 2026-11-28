#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# On the PYNQ-Z2: run magpie_run.py as root with the PYNQ environment
# (board name, XRT, pynq venv), from any shell:
#   ./run.sh                 every example
#   ./run.sh uart_hello -t 5 arguments go to magpie_run.py
cd "$(dirname "$0")"
exec sudo -E bash -c '
  for f in /etc/profile.d/boardname.sh /etc/profile.d/xrt_setup.sh /etc/profile.d/pynq_venv.sh; do
    [ -f "$f" ] && source "$f"
  done
  exec python3 magpie_run.py "$@"' magpie_run "$@"

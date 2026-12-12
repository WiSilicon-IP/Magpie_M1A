#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# Prints the canonical CPU RTL file list (absolute paths), one per line.
# Usage in run.sh:  vcs ... $(bash "$MAGPIE_ROOT/dv/cpu/regress/legacy/rtl_files.sh") tb_x.v
R="${MAGPIE_ROOT:?source flow/lib/env.sh first}/rtl"
for f in rfu alu bmu idu ifu lsu csr trigger pmp mul div forward hazard bp ras bp_fa fetch cdec core dtcm cpu_m1_top ibus_pipe2legacy axil_bridge cpu_m1_axil_top; do
  echo "$R/$f.v"
done

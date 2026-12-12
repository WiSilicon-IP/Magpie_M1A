#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set -u
cd "$(dirname "$0")/../../../.." || exit 1
for f in dv/formal/fpv/xcells/assert_*_[0-9].sv; do
  name=${f##*/assert_}; name=${name%.sv}
  case "$name" in a1p0_*) cfg=a1p0 ;; a1p8_*) cfg=a1p8 ;; *) cfg=a0p0 ;; esac
  [ -f "build/formal/fpv/xcells_proof_${name}/unr_${cfg}_prove.log" ] && continue
  FPV_SCRIPT_EXTRA='select -set old t:$check a:src=core_props.sv:* %i; delete @old; select *' \
    UNR_PROPS="xcells/assert_${name}.sv" bash dv/formal/fpv/run_fpv.sh -r "xcells_proof_${name}" -m prove -e 'abc pdr' -t 40 "unr_${cfg}"
done

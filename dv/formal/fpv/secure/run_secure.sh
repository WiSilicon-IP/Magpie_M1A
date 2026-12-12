#!/usr/bin/env bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# SBY prove (k-induction) of HSR-DBG-01 on dm (AUTH=1) + soc_sec. Prints SBY_RESULT.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd); cd "$ROOT"
export PATH=$HOME/tools/oss/oss-cad-suite/bin:$PATH
W=$ROOT/build/formal/secure; rm -rf "$W"; mkdir -p "$W/src"
# slang: static functions elaborate as conflicting drivers -> make them automatic in the scratch copy
for f in soc/rtl/dm.v ip/sys/soc_sec/rtl/sha256_core.v ip/sys/soc_sec/rtl/soc_sec_regs.v ip/sys/soc_sec/rtl/soc_sec.v; do
  sed -E 's/^(\s*)function (\[|integer|automatic)?/\1function automatic \2/; s/automatic automatic/automatic/' "$f" > "$W/src/$(basename $f)"
done
cp dv/formal/fpv/secure/fv_sec_dbg.sv "$W/src/"
cat > "$W/secure.sby" <<EOF
[options]
mode prove
depth 4

[engines]
smtbmc bitwuzla

[script]
plugin -i slang
read_slang --top fv_sec_dbg sha256_core.v soc_sec_regs.v soc_sec.v dm.v fv_sec_dbg.sv
prep -top fv_sec_dbg

[files]
$W/src/sha256_core.v
$W/src/soc_sec_regs.v
$W/src/soc_sec.v
$W/src/dm.v
$W/src/fv_sec_dbg.sv
EOF
( cd "$W" && timeout 3000 sby -f secure.sby > sby.log 2>&1 )
st=$(grep -h "DONE (" "$W/sby.log" | tail -1)
echo "SBY_RESULT: ${st:-no result (see $W/sby.log)}"
grep -h "Assert failed\|failed assertion\|summary:" "$W/sby.log" | head -8

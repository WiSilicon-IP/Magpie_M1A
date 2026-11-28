#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# Third-party IP leak check.
#   tools/check_ip_leak.sh            dev mode: scan files outside testbench/ (internal-only area)
#   tools/check_ip_leak.sh --release  release mode: testbench/ must not be present at all, scan everything
# Run from the root of a git checkout (scans tracked files) or of an exported package (no git, or
# nested inside another checkout: walks the directory). Fails if no file was scanned.
# testbench/ is internal: it names and wraps proprietary reference IP (a9soc / ARM). The GitHub release
# is cut from a whitelist export that never contains testbench/.
pat='a9soc|SYNOPSYS, INC|Synopsys, Inc|ARM Limited|OnlyOne Corporation|GISChip|DesignWare|Proprietary and Confidential|Cadence Design Systems'
mode=${1:-dev}; rc=0
top=$(git rev-parse --show-toplevel 2>/dev/null || true)
if [ -n "$top" ] && [ "$(cd "$top" && pwd -P)" = "$(pwd -P)" ]; then
  src="git"; list() { git ls-files; }
else
  src="walk"; list() { find . -type f ! -path './.git/*' | sed 's|^\./||' | sort; }
fi
if [ "$mode" = "--release" ]; then
  t=$(list | grep '^testbench/' | head -5); [ -n "$t" ] && { echo "RELEASE CHECK FAILED: testbench/ is present (internal only)"; rc=1; }
  files=$(list)
else
  files=$(list | grep -v '^testbench/')
fi
files=$(printf '%s\n' "$files" | grep -vE '^(tools/(check_ip_leak.sh|check_datasheet.py)|release/header_template.txt)$' | sed '/^$/d')
n=$(printf '%s\n' "$files" | sed '/^$/d' | wc -l)
if [ "$n" -eq 0 ]; then
  echo "IP-LEAK CHECK FAILED ($mode): 0 files scanned ($src) — run it from the checkout or package root"; exit 1
fi
hits=$(printf '%s\n' "$files" | tr '\n' '\0' | xargs -0 grep -IlE "$pat" -- 2>/dev/null || true)
[ -n "$hits" ] && { echo "IP-LEAK CHECK FAILED ($mode, $n files, $src):"; echo "$hits"; rc=1; }
[ $rc = 0 ] && echo "IP-LEAK CHECK OK ($mode, $n files scanned, $src)"
exit $rc

# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# Shared tool environment for Magpie_M1A (bash). Usage: source tools/env/env.sh
export VCS_ARCH_OVERRIDE=linux              # with -full64; "linux64" fails on WSL kernel 6.6 (verified by tbref lane)
export CDS_SKIP_OS_CHECK_ON_STARTUP=1     # Genus/Innovus: AlmaLinux 8.10 not on official list
export RISCV=/opt/riscv
export PATH=$RISCV/bin:$PATH
export PYTHON=/usr/bin/python3.12         # default python3 is 3.8; Calibre ships its own
# package root = two levels above this file (script-relative: works in a non-git export and
# never picks up an enclosing checkout when the package is nested inside another repository)
export MAGPIE_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
set -a; . "$MAGPIE_ROOT/tools/env/process.cfg"; set +a
# Queue for Synopsys licenses instead of failing when many lanes run in parallel
export SNPSLMD_QUEUE=true
export SNPS_MAX_WAITTIME=7200
export SNPS_MAX_QUEUETIME=7200
# CPU-load throttle shared by all regression scripts (keep load < 70 %)
. "$MAGPIE_ROOT/tools/env/throttle.sh"
# riscv-arch-test checkout used by dv/regress/arch (override with your own clone)
export ARCH_TEST=${ARCH_TEST:-$HOME/tools/src/riscv-arch-test}
# riscv-dv checkout used by dv/regress/riscvdv
export RISCVDV_SOURCE=${RISCVDV_SOURCE:-$HOME/tools/src/riscv-dv}

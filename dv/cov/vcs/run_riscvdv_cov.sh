#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# Coverage-instrumented riscv-dv lockstep campaign (same harness as dv/regress/riscvdv).
# Usage: source tools/env/env.sh; dv/cov/vcs/run_riscvdv_cov.sh [SEEDS] [JOBS] [START_SEED]
set -euo pipefail
R=${MAGPIE_ROOT:?source tools/env/env.sh first}
SEEDS=${1:-96}; JOBS=${2:-16}; START=${3:-2026090001}
CM=line+cond+branch+tgl+fsm
export RISCVDV_WORK=$R/flow/sim/work/cpuv-riscvdv-cov
export RISCVDV_REPORT=$RISCVDV_WORK/report
export RISCVDV_SIM_ARGS="-cm $CM -cm_name rdv_{seed} +vcs+lic+wait"
mkdir -p $RISCVDV_WORK $RISCVDV_REPORT
python3.12 $R/dv/regress/riscvdv/setup.py
RTL="rfu alu bmu idu ifu lsu csr trigger mul div forward hazard bp ras cdec core"
(cd $RISCVDV_WORK && vcs -full64 -sverilog -timescale=1ns/1ns +incdir+$R/rtl -top tb_riscvdv_lockstep -o simv \
   -cm $CM -cm_dir $RISCVDV_WORK/riscvdv.vdb -cm_hier $R/dv/cov/vcs/core.hier \
   $(for m in $RTL; do echo $R/rtl/$m.v; done) $R/dv/regress/riscvdv/tb_riscvdv_lockstep.v > vcs_build.log 2>&1)
cd $R && python3.12 dv/regress/riscvdv/campaign.py --seeds $SEEDS --jobs $JOBS --start-seed $START --all-seeds

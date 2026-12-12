# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
SHELL := /bin/bash
ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/../../../..)
WORK := $(if $(RISCVDV_WORK),$(RISCVDV_WORK),$(ROOT)/build/jobs/m1-riscvdv-07/work)
RTL := $(addprefix $(ROOT)/rtl/,rfu.v alu.v bmu.v idu.v ifu.v lsu.v csr.v trigger.v mul.v div.v forward.v hazard.v bp.v ras.v bp_fa.v fetch.v cdec.v core.v)
SEEDS ?= 160
JOBS ?= 4
START_SEED ?= 2026090001
.PHONY: campaign riscvdv build setup
campaign: setup build
	cd $(ROOT) && python3.12 dv/cpu/regress/riscvdv/campaign.py --seeds $(SEEDS) --jobs $(JOBS) --start-seed $(START_SEED)
riscvdv: campaign
setup:
	python3.12 $(ROOT)/dv/cpu/regress/riscvdv/setup.py
build:
	mkdir -p $(WORK)
	cd $(WORK) && vcs -full64 -sverilog -timescale=1ns/1ns +incdir+$(ROOT)/rtl -top tb_riscvdv_lockstep -o simv $(RISCVDV_BUILD_ARGS) $(RTL) $(ROOT)/dv/cpu/regress/riscvdv/tb_riscvdv_lockstep.v > vcs_build_fixed.log 2>&1

# Separate binary and work directory; coverage options can be passed with
# RISCVDV_BUILD_ARGS and RISCVDV_SIM_ARGS (the latter supports {seed}).
IRQ_WORK := $(if $(RISCVDV_WORK),$(RISCVDV_WORK),$(ROOT)/build/sim/cpuv-05)
.PHONY: campaign_irq build_irq
campaign_irq: build_irq
	cd $(ROOT) && RISCVDV_WORK=$(IRQ_WORK) python3.12 dv/cpu/regress/riscvdv/campaign_irq.py --seeds $(SEEDS) --jobs $(JOBS) --start-seed $(START_SEED)
build_irq:
	mkdir -p $(IRQ_WORK)
	RISCVDV_WORK=$(IRQ_WORK) python3.12 $(ROOT)/dv/cpu/regress/riscvdv/setup.py
	cd $(IRQ_WORK) && vcs -full64 -sverilog -timescale=1ns/1ns +incdir+$(ROOT)/rtl -top tb_riscvdv_irq -o simv_irq $(RISCVDV_BUILD_ARGS) $(RTL) $(ROOT)/dv/cpu/regress/riscvdv/tb_riscvdv_irq.v > vcs_build_irq.log 2>&1

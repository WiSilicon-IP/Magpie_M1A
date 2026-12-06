# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
SHELL := /bin/bash
ROOT := $(abspath ../..)
WORK ?= $(ROOT)/flow/sim/work/m1-lockstep-01
export REGRESS_WORK := $(WORK)
RTL := $(addprefix $(ROOT)/rtl/,rfu.v alu.v bmu.v idu.v ifu.v lsu.v csr.v trigger.v pmp.v mul.v div.v forward.v hazard.v bp.v ras.v bp_fa.v fetch.v cdec.v core.v)
VCS_FLAGS := -full64 -sverilog -timescale=1ns/1ns +incdir+$(ROOT)/rtl
.PHONY: all build clean
all: build
	cd $(ROOT) && python3.12 dv/regress/run_regression.py
build: $(WORK)/simv_random $(WORK)/simv_directed $(WORK)/simv_arch
$(WORK)/simv_random: $(RTL) random/tb_random_lockstep.v
	mkdir -p $(WORK)/build_random
	cd $(WORK)/build_random && vcs $(VCS_FLAGS) -top tb_random_lockstep $(RTL) $(ROOT)/dv/regress/random/tb_random_lockstep.v -o $(WORK)/simv_random -l build.log
$(WORK)/simv_directed: $(RTL) ../tb/tb_spike_lockstep.v
	mkdir -p $(WORK)/build_directed
	cd $(WORK)/build_directed && vcs $(VCS_FLAGS) -top tb_spike_lockstep $(RTL) $(ROOT)/dv/tb/tb_spike_lockstep.v -o $(WORK)/simv_directed -l build.log
$(WORK)/simv_arch: $(RTL) arch/tb_archtest.v
	mkdir -p $(WORK)/build_arch
	cd $(WORK)/build_arch && vcs $(VCS_FLAGS) -top tb_archtest $(RTL) $(ROOT)/dv/regress/arch/tb_archtest.v -o $(WORK)/simv_arch -l build.log
clean:
	rm -rf $(WORK)

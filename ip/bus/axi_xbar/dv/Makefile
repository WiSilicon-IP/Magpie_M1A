# =============================================================================
# axi_xbar / bus-system testbench (VCS)
#   make sim            crossbar with 5 memory slaves
#   make sim_apb        crossbar + axi2apb + 7 APB completers (system bus)
#   make regress        several seeds of both, plus PCLKDIV 1/2/3
#   make cov            merge coverage and write urgReport (HTML)
# Variables: SEED=<n> NTXN=<n> PCLKDIV=<n>
# Requires: source tools/env/env.sh  (VCS_ARCH_OVERRIDE=linux, -full64)
# =============================================================================
ROOT    := $(abspath ../../..)
BUS     := $(ROOT)/bus
WORK    := work
SEED    ?= 1
NTXN    ?= 3000
PCLKDIV ?= 1
SEEDS   ?= 1 2 3 4 5 6 7 8

VCS      = vcs -full64 -sverilog -timescale=1ns/1ps -assert svaext -lca \
           -cm line+cond+fsm+tgl+branch+assert \
           -cm_hier cm_hier.cfg +lint=TFIPC-L -j12 -l $(WORK)/$@.compile.log

SRCS    := $(BUS)/axi_xbar/dv/bfm/axi_tb_pkg.sv \
           $(BUS)/axi_xbar/dv/bfm/bus_sb_pkg.sv \
           $(BUS)/axi_xbar/dv/bfm/axi_master_bfm.sv \
           $(BUS)/axi_xbar/dv/bfm/axi_mem_slave.sv \
           $(BUS)/axi2apb/dv/apb_mem_slave.sv \
           $(BUS)/axi_xbar/sva/axi4_checker.sv \
           $(BUS)/axi2apb/sva/apb4_checker.sv \
           $(BUS)/axi_xbar/rtl/axi_xbar_decerr.v \
           $(BUS)/axi_xbar/rtl/axi_xbar.v \
           $(BUS)/axi2apb/rtl/axi2apb.v \
           $(BUS)/axi_xbar/dv/tb_axi_xbar.sv

.PHONY: sim sim_apb build build_apb regress cov clean

$(WORK):
	mkdir -p $(WORK)

build: | $(WORK)
	$(VCS) -cm_dir $(WORK)/cov_xbar.vdb -top tb_axi_xbar -o $(WORK)/simv_xbar $(SRCS)

build_apb: | $(WORK)
	$(VCS) -cm_dir $(WORK)/cov_sys.vdb +define+USE_APB -top tb_axi_xbar -o $(WORK)/simv_sys $(SRCS)

sim: build
	$(WORK)/simv_xbar +ntb_random_seed=$(SEED) +NTXN=$(NTXN) -cm line+cond+fsm+tgl+branch+assert \
	  -cm_name xbar_s$(SEED) -l $(WORK)/xbar_s$(SEED).log

sim_apb: build_apb
	$(WORK)/simv_sys +ntb_random_seed=$(SEED) +NTXN=$(NTXN) +PCLKDIV=$(PCLKDIV) \
	  -cm line+cond+fsm+tgl+branch+assert -cm_name sys_s$(SEED)_d$(PCLKDIV) \
	  -l $(WORK)/sys_s$(SEED)_d$(PCLKDIV).log

regress: build build_apb
	@for s in $(SEEDS); do \
	  $(WORK)/simv_xbar +ntb_random_seed=$$s +NTXN=$(NTXN) -cm line+cond+fsm+tgl+branch+assert \
	    -cm_name xbar_s$$s -l $(WORK)/xbar_s$$s.log > /dev/null & \
	  for d in 1 2 3; do \
	    $(WORK)/simv_sys +ntb_random_seed=$$s +NTXN=$(NTXN) +PCLKDIV=$$d \
	      -cm line+cond+fsm+tgl+branch+assert -cm_name sys_s$${s}_d$$d \
	      -l $(WORK)/sys_s$${s}_d$$d.log > /dev/null & \
	  done; \
	  wait; \
	done
	@grep -H -E "TEST (PASSED|FAILED)" $(WORK)/xbar_s*.log $(WORK)/sys_s*.log | sort

cov:
	urg -full64 -dir $(WORK)/cov_xbar.vdb -report $(WORK)/urgReport_xbar -format both -log $(WORK)/urg_xbar.log
	urg -full64 -dir $(WORK)/cov_sys.vdb  -report $(WORK)/urgReport_sys  -format both -log $(WORK)/urg_sys.log

clean:
	rm -rf $(WORK) csrc ucli.key vc_hdrs.h

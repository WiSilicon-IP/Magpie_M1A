<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary -->
# v1.x legacy directed tests that are not run as ports (29 of 89)

`run.py` / `run_debug.py` report these as BLOCKED: they probe 4-stage internals (category c) or need the SoC
or RV32A build (category b). The other 60 are ported and must PASS. This file maps each blocked test to the m1a3
checks that verify the same behaviour (pass/fail checkers, not coverage alone). P1.6 step 8, 2026-12-05.

Abbreviations — lanes of `dv/cpu/cov/run_cov.sh --closure`:

| Key | Check |
|---|---|
| GAPS | `dv/cpu/cov/tests/tb_cov_legacy_gaps.sv` (lane `legacy-gaps`), written for the gaps this mapping found |
| IRQB | `dv/cpu/cov/tests/irq_boundary.py` + `tb_cov_irq_boundary.sv`: msip/mtip/meip × 21 instruction classes × taken / deferred behind an older load, 11 synchronous cases (cause, mtval, mepc, no data request) |
| WRAP | `dv/cpu/cov/tests/tb_cov_wrapper.sv` on `cpu_m1_top` + adapter (closure-boundaries) |
| WALK | `dv/cpu/cov/tests/tb_cov_walking.sv` (USE_WRAPPER: reset_pc pin over 31 bit positions, walking data / address / abstract debug) |
| FAULTS | `dv/cpu/cov/tests/tb_cov_faults.sv` (wfi_software / wfi_timer / wfi_external, fetch faults) |
| LDBG | `dv/cpu/legacy/tb_legacy_debug.sv` (`wfi_wake_stall`, `wfi_debug_irq_priority`) |
| RV32A | `dv/cpu/legacy/run_rv32a.py` (runs the five RV32A legacy tests on m1a3) |
| PA | `dv/cpu/cov/tests/pmp_atomic.py` (Spike lockstep: predictor / RAS / hazards / CSR classes) |
| COSIM | `dv/cosim` + `dv/nightly` (Spike commit/trap comparison under random IRQ, latency, grant denial) |
| RVDV-IRQ | riscv-dv IRQ corpus with the IRQ comparator |
| SOC | `dv/soc/run_soc_tests.sh` with CPU_V2=1 (lanes `soc-lockstep`, SoC regression) |

| Test | Cat. | Original intent | m1a3 evidence | Verdict |
|---|---|---|---|---|
| a3_dtcm | b | v1 core DTCM window / arbitration | m1a3 has no DTCM | N/A |
| amo_resv | b | LR, same-word store, SC fails | RV32A; `amo/amo_lockstep.py` | covered |
| bp_ras_redirect | c | structural gate on the 4-stage RAS redirect | legacy bp_ras_cov, p18_core_bpras (PASS); PA patched_ras_*; `tb_cov_units` RAS | covered (behaviour) |
| bp_way1 | c | way-1 of the 2-way BTB | `bp_fa` is direct-mapped, one entry per word; index aliasing in PA and COSIM | N/A (no ways) |
| cnd_e_reset_cross | c | 32-bit instruction spanning a word at a halfword reset vector | GAPS reset_cross (two spanning instructions from reset_pc = 2); WALK (16-bit at every reset bit) | covered |
| csr_irq_cov | c | CSR rw/rs/rc, counters; pulse while MIE = 0 pending, taken when enabled | GAPS pending_mie0 (mip.MEIP, immediate entry, mstatus, cleared in handler); legacy csr_ro_unimpl, PA csr_classes | covered |
| ctl2_stress | c | per-block IRQ sweep under latency vs a no-IRQ Spike reference | IRQB (per instruction class, deferred behind loads); COSIM, RVDV-IRQ, `scripts/run_stress.sh` (random) | partial: random instead of an exhaustive per-block sweep |
| fetch_rv32c | b | system_pynq board wrapper (LEDs, button IRQ) | SOC gpio (GPIO out + IRQ) with RVC firmware; legacy p16_core_if | partial: board wrapper itself is FPGA-lane scope (step 8 board run) |
| illegal_munit_cov | c | reserved RVC encodings trap, c.lui x0 hint retires | GAPS illegal_1406, illegal_2002, hint_6005; IRQB reserved_addi16sp / reserved_clui; COSIM illegal_instr | covered (m1a3 policy: mtval = 0 for illegal 16-bit encodings, `docs/dv_plan.md`) |
| irq_collision | c | pulse in the IRQ-entry cycle absorbed, a later pulse gives exactly one more IRQ | GAPS irq_collision | covered |
| irq_sweep | c | per-instruction IRQ sweep under wait states, entry-latency bound | IRQB; COSIM; RVDV-IRQ | partial: no explicit latency bound (IRQB times out at 200 cycles) |
| mem2_atomic | b | LR/SC/AMO datapath with stalls | RV32A (`+stall +delay=2`); amo_lockstep; nightly riscv_amo | covered |
| mem_wrapper | b | cpu_m1_top wrapper vs bare core equivalence over wait configs | WRAP (21 cases), WALK USE_WRAPPER, SOC (CPU_V2), soc-lockstep | partial: no bare-vs-wrapper equivalence run (the wrapper only adds the dbg/sticky-trap registers) |
| misalign_trap | c | precise lw/sw misaligned cause/mtval, no bus request | IRQB load_align / store_align; SOC boot_sram; COSIM unaligned_* | covered |
| msip_directed | c | level msip trap CSRs and resume | IRQB software_*; FAULTS wfi_software; WRAP software; SOC clint | covered |
| p17_core_trap | c | ecall / ebreak / illegal / misaligned, IRQ at ALU and load-use | IRQB sync_* and alu / load; legacy mepc_directed; COSIM | covered |
| pipeline_hazard | c | structural gate on forwarding / load-use | PA hazards_and_reservation; legacy muldiv_hazard, csr_fwd; `tb_cov_pipeline` | covered (behaviour) |
| pmp_lr_errata | b | PMP TOR / lock, misaligned LR/SC/AMO, LR permission | RV32A pmp_errata; PA pmp_*_{lr,sc,amo} | covered |
| ras_recovery_cov | c | RAS mispredict recovery, wrong-path return not committed | PA predictor_older_load, patched_ras_redirect_mispredict; `tb_cov_units` | covered |
| reset_pc_pin | b | reset_pc pin, then WFI wake | WALK (reset_pc pin, 31 positions); LDBG wfi cases | covered |
| rv32a_directed | b | RV32A self-check, IRQ on an AMO read beat | RV32A | covered |
| rv32c_cross_cov | c | compressed call, cross-word assembly | legacy p16_core_if, stall_xboundary; FAULTS fetch_second; PA patched_spanning_jal; GAPS reset_cross | covered |
| soc_power_irq | b | power_irq example: timer + UART ISRs while polling mtime | SOC timer, uart_loop, clint, wfi_clock | partial: the example firmware itself runs in the step-8 FPGA-shell simulation of all examples |
| tgl_amo_addr | b | LR/SC and AMOADD over 30 address bits | RV32A; WALK lr.w over walked addresses | covered |
| trap_interrupt | c | IRQ after a 16-bit instruction: mepc at a halfword, mret resume | GAPS rvc_irq (victims at 0x18 / 0x1a / 0x1c, mepc, mret resume) | covered |
| trap_irq_lockstep | c | same scenario with mstatus = 0x1880 and Spike prefix | GAPS rvc_irq (mstatus 0x1880 in the handler); COSIM / RVDV-IRQ (Spike) | covered |
| wfi_external_pulse | b | WFI woken by a 1-cycle external pulse in the wrapper | WRAP external_pulse (mepc, mcause, asleep cleared); LDBG wfi_wake_stall (bus quiet, no retire while asleep) | covered |
| wfi_wake_mie0 | c | MIE = 0 wake: WFI retires once, no trap | LDBG wfi_wake_stall `(1,0,1,0)` | covered |
| wfi_wake_mie1 | c | MIE = 1 wake: handler, mepc = successor | LDBG; FAULTS wfi_*; WRAP timer | covered |

Summary: 22 covered, 5 partial (random or system-level evidence instead of the original exhaustive or
board-level form; reasons above), 2 not applicable to m1a3 (no DTCM, no BTB ways).

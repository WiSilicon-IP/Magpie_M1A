// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// core_props.sv — architectural invariants for the Magpie core, written as
// clocked immediate assertions over core internals (hierarchical references).
// The checker keeps a small "RVFI-lite" shadow of the architectural PC:
//   arch_pc  = PC of the next instruction that must commit (or trap),
// updated from WB-stage commits, trap entries, mret and debug entry/resume.
//
// Groups (ids match the HTML report):
//   C01-C04  precise commit / trap entry (ERRATA-0004/0010/0011 area)
//   C05-C08  interrupt gating, cause and mstatus stack
//   C09-C12  debug mode (ERRATA-0008/0012 area)
//   C13      store / AMO side effects only from committing instructions (ERRATA-0007)
//   S01-S04  CSR read-after-write and WARL / lock state (ERRATA-0005/0013/0014/0015)
//   S05-S07  CSR address legality (privileged-spec compliance, see report)
`include "def.vh"
`define C  fv_core.u_core
`define CS fv_core.u_core.u_csr

module core_props #(
    parameter RV32A       = 0,
    parameter PMP_ENTRIES = 0
) (
    input wire        clk,
    input wire        resetn,
    input wire        d_mem_valid,
    input wire [ 3:0] d_mem_wstrb,
    input wire        mem_stall,
    input wire        meip,
    input wire        msip,
    input wire        mtip
);
    // ------------------------------------------------------------------
    // WB-stage events
    // ------------------------------------------------------------------
    wire wb_v      = `C.ex_wb_valid_r;
    wire retire    = `C.wb_instr_retired;
    wire trap_in   = `C.wb_trap_enter;
    wire irq_in    = `C.wb_take_irq && !`C.core_mem_stall;
    wire sync_in   = (`C.wb_take_sync_trap || `C.wb_take_data_trap) && !`C.core_mem_stall;
    wire mret_x    = `C.wb_trap_exit;
    wire dbg_in    = `C.debug_halt_enter;
    wire dbg_mode  = `C.debug_mode;
    wire dbg_res   = `C.debug_resume_exit;

    // Architectural successor of the instruction in WB (if it commits)
    wire [31:0] wb_npc = `C.ex_wb_is_mret_r         ? `C.mepc_o :
                         `C.ex_wb_is_branch_taken_r ? `C.ex_wb_pc_plus_imm_r :
                         `C.ex_wb_is_jal_r          ? `C.ex_wb_pc_plus_imm_r :
                         `C.ex_wb_is_jalr_r         ? (`C.ex_wb_alu_result_r & ~32'd1) :
                                                      `C.ex_wb_pc_plus_4_r;

    // ------------------------------------------------------------------
    // Shadow architectural PC
    // ------------------------------------------------------------------
    reg        arch_ok;      // shadow is known (cleared only while in debug mode)
    reg [31:0] arch_pc;
    wire [31:0] arch_after = retire ? wb_npc : arch_pc;   // PC to resume at after this cycle

    always @(posedge clk) begin
        if (!resetn) begin
            arch_ok <= 1'b1;
            arch_pc <= 32'h0;                       // RESET_PC
        end else if (dbg_res) begin
            arch_ok <= 1'b1;
            arch_pc <= `C.dpc_o;
        end else if (dbg_in) begin
            arch_ok <= 1'b0;                        // re-armed from dpc on resume
        end else if (trap_in) begin
            arch_pc <= `C.mtvec_o;
        end else if (retire) begin
            arch_pc <= wb_npc;
        end
    end

    // ------------------------------------------------------------------
    // C01..C04 precise commit
    // ------------------------------------------------------------------
    always @(posedge clk) if (resetn && arch_ok && !dbg_mode) begin
        // C01: every committed instruction is the architectural successor
        if (retire)                         C01_commit_pc_continuity:  assert (`C.ex_wb_pc_r == arch_pc);
        // C02: a synchronous / data exception is taken on the architectural PC
        if (sync_in)                        C02_sync_trap_pc:          assert (`C.ex_wb_pc_r == arch_pc &&
                                                                               `C.wb_trap_pc_for_mepc == arch_pc);
        // C03: interrupt entry saves the precise resume PC (no dropped / duplicated instr)
        if (irq_in)                         C03_irq_mepc_precise:      assert (`C.wb_trap_pc_for_mepc == arch_after);
    end
    // C04: interrupt entry writes mtval = 0 (priv spec 3.1.16, ERRATA-0010)
    always @(posedge clk) if (resetn && irq_in && !sync_in)
                                            C04_irq_mtval_zero:        assert (`C.wb_trap_mtval == 32'h0);

    // ------------------------------------------------------------------
    // C05..C08 interrupt gating / cause / mstatus stack
    // ------------------------------------------------------------------
    wire mei_en = `CS.ext_irq_visible & `CS.mie_meie;   // v1.3b: ext source incl. WFI pulse wake
    wire msi_en = msip & `CS.mie_msie;
    wire mti_en = mtip & `CS.mie_mtie;
    always @(posedge clk) if (resetn && irq_in && !sync_in) begin
        C05_irq_only_when_enabled:  assert (`CS.mstatus_mie && (mei_en || msi_en || mti_en) && !dbg_mode);
        C06_irq_cause_priority:     assert (`C.wb_trap_cause == (mei_en ? `MCAUSE_EXT_IRQ :
                                                                  msi_en ? `MCAUSE_MSW_IRQ :
                                                                           `MCAUSE_TIMER_IRQ));
    end

    reg        p_trap, p_mret, p_mie, p_mpie, p_dbgw;
    reg [31:0] p_mtvec;
    always @(posedge clk) begin
        p_trap  <= resetn && trap_in;
        p_mret  <= resetn && mret_x && !trap_in;
        p_mie   <= `CS.mstatus_mie;
        p_mpie  <= `CS.mstatus_mpie;
        p_dbgw  <= `C.dbg_csr_acc_en && `C.dm_acc_write;
        p_mtvec <= `C.mtvec_o;
    end
    always @(posedge clk) if (resetn && !p_dbgw) begin
        if (p_trap) C07_trap_mstatus_stack: assert (!`CS.mstatus_mie && (`CS.mstatus_mpie == p_mie));
        if (p_mret) C08_mret_mstatus_pop:   assert ((`CS.mstatus_mie == p_mpie) && `CS.mstatus_mpie);
    end

    // ------------------------------------------------------------------
    // C09..C12 debug
    // ------------------------------------------------------------------
    always @(posedge clk) if (resetn) begin
        // C09: nothing commits and no store leaves the core while halted
        if (dbg_mode) C09_no_commit_in_debug: assert (!retire && !(d_mem_valid && |d_mem_wstrb && !mem_stall));
        // C10: single step with dcsr.stepie = 0 must not take an interrupt (ERRATA-0012).
        //      v1.3b implements dcsr.stepie; with stepie = 1 interrupts are allowed (Debug spec 4.9.1).
        if (`C.debug_step_pending && !dbg_mode && !`C.dcsr_stepie)
                      C10_step_masks_irq:     assert (!irq_in);
    end
    // C11: ebreak with dcsr.ebreakm enters debug with cause=1 and dpc = ebreak PC (ERRATA-0008)
    wire ebreak_entry = dbg_in && `C.wb_ebreak_debug_entry && !`C.debug_halt_pending &&
                        !`C.debug_step_pending && !`C.wb_take_trigger;
    always @(posedge clk) if (resetn && ebreak_entry)
        C11_ebreak_debug_entry: assert ((`C.debug_halt_cause_w == 3'd1) &&
                                        (`C.debug_halt_pc_w == `C.ex_wb_pc_r) && !retire);
    // C12: halt / step entry saves the precise resume PC in dpc
    wire halt_entry = dbg_in && !`C.wb_ebreak_debug_entry && !`C.wb_take_trigger;
    always @(posedge clk) if (resetn && arch_ok && halt_entry)
        C12_halt_dpc_precise: assert (`C.debug_halt_pc_w == arch_after);

    // C16: a resume request always redirects fetch to dpc (also while a bus access is pending)
    always @(posedge clk) if (resetn && dbg_res)
        C16_resume_redirects_to_dpc: assert (`C.pc_redirect && (`C.redirect_target == `C.dpc_o));
    // C15: dcsr.cause encoding + priority per Debug spec 1.0 table 4.2
    //      (trigger 2 > ebreak 1 > [resethaltreq 5, n/a] > haltreq 3 > step 4)
    wire [2:0] exp_cause = `C.wb_take_trigger       ? 3'd2 :
                           `C.wb_ebreak_debug_entry ? 3'd1 :
                           (`C.debug_halt_pending || `C.dm_halt_req) ? 3'd3 :   // same-cycle haltreq counts
                           `C.debug_step_pending    ? 3'd4 : 3'd3;
    always @(posedge clk) if (resetn && dbg_in)
        C15_dcsr_cause_priority: assert (`C.debug_halt_cause_w == exp_cause);
    // C14: dcsr.cause is written only on entry from non-debug mode; while halted it
    //      changes only through an abstract-command write of dcsr
    reg       p_dbg_mode, p_dcsr_wr;
    reg [2:0] p_cause;
    always @(posedge clk) begin
        p_dbg_mode <= resetn && dbg_mode;
        p_dcsr_wr  <= `C.dbg_csr_acc_en && `C.dm_acc_write && (`C.dm_acc_regno[11:0] == `CSR_DCSR);
        p_cause    <= `CS.dcsr_cause_reg;
    end
    always @(posedge clk) if (resetn && p_dbg_mode && dbg_mode && !p_dcsr_wr)
        C14_dcsr_cause_sticky_in_debug: assert (`CS.dcsr_cause_reg == p_cause);

    // ------------------------------------------------------------------
    // C13 memory side effects only from instructions that commit
    // ------------------------------------------------------------------
    // st_mem: the instruction now in EX/MEM has already written memory.
    // st_wb : the instruction now in EX/WB wrote memory while in EX/MEM.
    reg st_mem, st_wb;
    // cpu_m1_top contract: a D-request is taken only in a cycle with mem_stall == 0 (d_fire)
    wire mem_wr  = d_mem_valid && (|d_mem_wstrb) && !mem_stall;
    wire mem_adv = `C.ex_mem_advance_to_wb && !`C.core_mem_stall && !dbg_mode && !dbg_in;
    wire mem_hold = `C.core_mem_stall;
    always @(posedge clk) begin
        if (!resetn) begin
            st_mem <= 1'b0;
            st_wb  <= 1'b0;
        end else begin
            if (!mem_hold) begin
                st_wb  <= mem_adv && (st_mem || mem_wr);
                st_mem <= 1'b0;
            end else begin
                st_mem <= st_mem || mem_wr;
            end
        end
    end
    always @(posedge clk) if (resetn) begin
        // squashing a MEM-stage instruction that already stored
        if (`C.ex_mem_valid_r && (st_mem || mem_wr) && !mem_hold && !mem_adv)
            C13a_no_squash_after_store: assert (0);
        // a WB instruction that stored must commit
        if (wb_v && st_wb && !mem_hold)
            // exception (HSR-CPU-05, BUS_ERR_EN=1): the slave answered the store with a bus
            // error, so the instruction takes a store access fault instead of committing
            C13b_store_commits:         assert (retire || `C.wb_bus_data_fault ||
                                                (`C.ex_wb_is_amo_r && `C.ex_wb_pmp_data_fault_r));
    end

    // C17 (DCLS lane request): every committed load / store / AMO performed a data-bus
    // access (BP-mispredict bug: predicted-taken load/store retired with its access
    // cancelled). SC is excluded: a failing SC legitimately makes no access.
    reg acc_mem, acc_wb;
    wire mem_acc = d_mem_valid && !mem_stall;          // request taken (d_fire)
    always @(posedge clk) begin
        if (!resetn) begin
            acc_mem <= 1'b0;
            acc_wb  <= 1'b0;
        end else if (!mem_hold) begin
            acc_wb  <= mem_adv && (acc_mem || mem_acc);
            acc_mem <= 1'b0;
        end else begin
            acc_mem <= acc_mem || mem_acc;
        end
    end
    always @(posedge clk) if (resetn && retire && !mem_hold &&
                              (`C.ex_wb_is_load_r || `C.ex_wb_is_store_r) && !`C.ex_wb_amo_is_sc_r)
        C17_mem_instr_commits_with_access: assert (acc_wb);

    // ------------------------------------------------------------------
    // S01..S04 CSR
    // ------------------------------------------------------------------
    // Architectural value of a non-volatile CSR (mip / counters / triggers excluded)
    function automatic [32:0] arch_csr(input [11:0] a);   // {known, value}
        case (a)
            `CSR_MSTATUS : arch_csr = {1'b1, `CS.mstatus_val};
            `CSR_MISA    : arch_csr = {1'b1, `CS.misa_val};
            `CSR_MIE     : arch_csr = {1'b1, `CS.mie_val};
            `CSR_MTVEC   : arch_csr = {1'b1, `CS.mtvec_val};
            `CSR_MSCRATCH: arch_csr = {1'b1, `CS.mscratch};
            `CSR_MEPC    : arch_csr = {1'b1, `CS.mepc_reg};
            `CSR_MCAUSE  : arch_csr = {1'b1, `CS.mcause_reg};
            `CSR_MTVAL   : arch_csr = {1'b1, `CS.mtval_reg};
            `CSR_DPC     : arch_csr = {1'b1, `CS.dpc_reg};
            `CSR_DSCRATCH0: arch_csr = {1'b1, `CS.dscratch0_reg};
            `CSR_DCSR    : arch_csr = {1'b1, `CS.dcsr_val};
            default      : arch_csr = {1'b0, 32'h0};
        endcase
    endfunction
    wire [32:0] wb_csr_arch = arch_csr(`C.ex_wb_csr_addr_r);
    wire wb_is_csr_rd = retire && (`C.ex_wb_wb_sel_r == `WB_SEL_CSR) && !`C.ex_wb_is_amo_r;
    always @(posedge clk) if (resetn && !dbg_mode) begin
        // S01: the old value a CSR instruction returns / modifies is the current CSR value
        if ((wb_is_csr_rd || `C.wb_csr_we) && wb_csr_arch[32])
            S01_csr_read_after_write: assert (`C.ex_wb_csr_rdata_r == wb_csr_arch[31:0]);
    end

    // PMP lock / WARL state invariants (only meaningful when PMP_ENTRIES != 0)
    reg [7:0]  p_cfg  [0:7];
    reg [31:0] p_addr [0:7];
    integer k;
    always @(posedge clk) for (k = 0; k < 8; k = k + 1) begin
        p_cfg[k]  <= `CS.pmpcfg_r[k];
        p_addr[k] <= `CS.pmpaddr_r[k];
    end
    reg past_ok;
    always @(posedge clk) past_ok <= resetn;
    genvar g;
    generate for (g = 0; g < 8; g = g + 1) begin : g_pmp
        if (g < PMP_ENTRIES) begin : g_on
            always @(posedge clk) if (resetn && past_ok) begin
                // S02a: a locked entry's cfg and addr never change (until reset)
                if (p_cfg[g][7]) S02a_pmp_lock_entry: assert (`CS.pmpcfg_r[g] == p_cfg[g] &&
                                                              `CS.pmpaddr_r[g] == p_addr[g]);
            end
            if (g + 1 < PMP_ENTRIES) begin : g_tor
                always @(posedge clk) if (resetn && past_ok) begin
                    // S02b: pmpaddr[i] is also locked when entry i+1 is locked TOR (ERRATA-0013)
                    if (p_cfg[g+1][7] && p_cfg[g+1][4:3] == 2'b01)
                        S02b_pmp_lock_tor_base: assert (`CS.pmpaddr_r[g] == p_addr[g]);
                end
            end
            always @* if (resetn) begin
                // S03: R=0,W=1 is reserved and must never be stored (ERRATA-0014)
                S03_pmp_no_w_without_r:  assert (!(`CS.pmpcfg_r[g][1] && !`CS.pmpcfg_r[g][0]));
                // S04: pmpcfg[6:5] are WIRI zero (ERRATA-0015)
                S04_pmp_cfg_reserved_zero: assert (`CS.pmpcfg_r[g][6:5] == 2'b00);
            end
        end
    end endgenerate

    // ------------------------------------------------------------------
    // S05..S07 CSR address legality (priv spec 2.1 / debug spec 4.9)
    // ------------------------------------------------------------------
    wire [11:0] wa = `C.ex_wb_csr_addr_r;
    wire wb_is_csr_instr = retire && (`C.ex_wb_instr_r[6:0] == 7'b1110011) &&
                           (`C.ex_wb_instr_r[14:12] != 3'b000);
    // Write attempt per priv spec 2.8: CSRRW(I) always writes; CSRRS/CSRRC(I) write when the
    // rs1/uimm FIELD is non-zero (not the register value).
    wire csr_writes = (`C.ex_wb_instr_r[13:12] == 2'b01) || (`C.ex_wb_instr_r[19:15] != 5'd0);
    // Implemented CSR set = ERRATA-0024 4096-address table (Hans 2026-11-26: fix per spec,
    // build/jobs/cpu-v1.3-fv-debug/report.html). WARL-zero slots count as implemented.
    function automatic implemented(input [11:0] a);
        case (a)
            12'h300, 12'h301, 12'h304, 12'h305, 12'h310, 12'h320,
            12'h340, 12'h341, 12'h342, 12'h343, 12'h344,
            12'h7a0, 12'h7a1, 12'h7a2, 12'h7a3, 12'h7a4,
            12'h7b0, 12'h7b1, 12'h7b2,
            12'hb00, 12'hb02, 12'hb80, 12'hb82,
            12'hc00, 12'hc02, 12'hc80, 12'hc82,
            12'hf11, 12'hf12, 12'hf13, 12'hf14, 12'hf15: implemented = 1'b1;
            default: implemented = ((a >= 12'h323) && (a <= 12'h33f)) ||
                                   ((a >= 12'hb03) && (a <= 12'hb1f)) ||
                                   ((a >= 12'hb83) && (a <= 12'hb9f)) ||
                                   ((a >= 12'h3a0) && (a <= 12'h3af)) ||
                                   ((a >= 12'h3b0) && (a <= 12'h3ef));
        endcase
    endfunction
    always @(posedge clk) if (resetn && wb_is_csr_instr) begin
        // S05: debug-only CSRs (0x7B0-0x7BF) are not accessible outside debug mode
        S05_debug_csr_mmode_access: assert (wa[11:4] != 8'h7B);
        // S06: a write to a read-only CSR (addr[11:10]==2'b11) must trap
        S06_ro_csr_write:           assert (!(csr_writes && wa[11:10] == 2'b11));
        // S07: access to an unimplemented CSR must trap (documented deviation candidate)
        S07_unimplemented_csr:      assert (implemented(wa) || wa[11:4] == 8'h7B);
    end

    // S08 (ERRATA-0024 positive check): a CSR instruction in WB that targets a debug-only,
    // read-only (when writing) or unimplemented CSR takes an illegal-instruction trap with
    // mtval = instruction bits.
    wire wb_csr_any = wb_v && (`C.ex_wb_instr_r[6:0] == 7'b1110011) && (`C.ex_wb_instr_r[14:12] != 3'b000);
    wire wb_csr_bad = (wa[11:4] == 8'h7B) || (csr_writes && wa[11:10] == 2'b11) ||
                      !(implemented(wa) || wa[11:4] == 8'h7B);
    always @(posedge clk) if (resetn && wb_csr_any && wb_csr_bad && !dbg_mode && !`C.core_mem_stall &&
                              !`C.wb_take_trigger && !`C.ex_wb_pmp_if_fault_r)
        S08_bad_csr_traps_illegal: assert (`C.wb_take_sync_trap &&
                                           `C.wb_trap_cause == `MCAUSE_ILLEGAL_INSTRUCTION &&
                                           `C.wb_trap_mtval == `C.ex_wb_instr_r);

    // ------------------------------------------------------------------
    // Reachability covers (vacuity guard; run with `mode cover`)
    // ------------------------------------------------------------------
    always @(posedge clk) if (resetn) begin
        K01_cover_retire:    cover (retire);
        K02_cover_irq:       cover (irq_in);
        K03_cover_sync_trap: cover (sync_in);
        K04_cover_mret:      cover (mret_x && retire);
        K05_cover_debug:     cover (dbg_in);
        K06_cover_store:     cover (mem_wr && !mem_hold);
        K07_cover_csr_write: cover (`C.wb_csr_we);
        K08_cover_irq_after_csr_write: cover (irq_in && `C.ex_wb_csr_we_r);
    end
endmodule
`undef C
`undef CS

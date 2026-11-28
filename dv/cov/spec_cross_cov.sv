// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// Speculation x event functional coverage (lane/fault, ERRATA-0028 follow-up).
//
// ERRATA-0028 escaped 100 % line coverage because nothing measured *which instruction*
// sits in MEM while a branch-prediction recovery is armed, nor what else happens in
// that cycle. This observer is bound into every `core` instance and records:
//
//   kind  : class of the MEM-stage instruction whose own misprediction arms a MEM-level
//           redirect (a predicted-taken load/store/AMO/CSR/... is a "non-branch" kind)
//   event : what coexists with that armed redirect in the same cycle (WB trap / irq /
//           mret / debug halt / single-step / WFI / memory stall / own PMP fault / ...)
//           plus a short "wrong-path window" after the redirect fired.
//
// Two outputs:
//   * SV covergroup cg_spec_x_event (kind x event cross, visible in urg / simv.vdb)
//   * spec_cross_cov.tsv in the run directory (kind, event, hits) for the lane's own
//     merge / hole report: dv/cov/spec_cov_report.py
// Pure observer: no driver, no force. Safe to add to any testbench that has `core`.
`timescale 1ns/1ns

module spec_cross_cov_observer (
    input         clk,
    input         resetn,
    // MEM stage
    input         ex_mem_valid_r,
    input  [31:0] ex_mem_instr_r,
    input         ex_mem_mispredict_r,
    input         ex_mem_is_branch_taken_r,
    input         ex_mem_trigger_hit_r,
    input         ex_mem_pmp_if_fault_r,
    input         ex_mem_is_misaligned_r,
    input         ex_mem_illegal_r,
    input         mem_ras_mispredict,
    input         mem_trigger_hit,
    input         pmp_data_fault,
    input         amo_mem_hold,
    input         core_mem_stall,
    input         pc_redirect,
    input         redirect_from_mem,
    // EX stage (prediction injected on a non-branch)
    input         if_ex_valid,
    input  [31:0] if_ex_instr,
    input         if_ex_pred_taken,
    // WB / control events
    input         wb_take_irq,
    input         wb_take_sync_trap,
    input         wb_take_data_trap,
    input         wb_take_trigger,
    input         wb_ebreak_debug_entry,
    input         ex_wb_valid_r,
    input         ex_wb_is_mret_r,
    input         ex_wb_is_dret_r,
    input         debug_mode,
    input         debug_halt_enter,
    input         dcsr_step,
    input         debug_resume_redirect,
    input         wfi_enter,
    input         wfi_sleep,
    input         wfi_wake,
    input         irq_pending,
    input         dm_halt_req
);
    // ---------------------------------------------------------------- kinds
    localparam integer NK = 19;
    localparam integer K_BR_T = 0, K_BR_NT = 1, K_JAL = 2, K_JALR = 3, K_RAS = 4, K_ALU = 5,
                       K_LOAD = 6, K_STORE = 7, K_AMO = 8, K_LR = 9, K_SC = 10, K_CSR = 11,
                       K_FENCE = 12, K_FENCEI = 13, K_MRET = 14, K_ECALL = 15, K_WFI = 16,
                       K_MULDIV = 17, K_ILLEGAL = 18;
    // ---------------------------------------------------------------- events
    localparam integer NE = 23;
    localparam integer E_CLEAN = 0, E_STALL = 1, E_WB_IRQ = 2, E_WB_SYNC = 3, E_WB_DATA = 4,
                       E_WB_MRET = 5, E_WB_DRET = 6, E_DBG_HALT = 7, E_DBG_STEP = 8,
                       E_WB_TRIG = 9, E_WFI_ENTER = 10, E_WFI_WAKE = 11, E_DBG_RESUME = 12,
                       E_SELF_PMP = 13, E_SELF_MISAL = 14, E_SELF_TRIG = 15, E_IRQ_PEND = 16,
                       E_HALTREQ = 17, E_EBREAK_DBG = 18, E_AMO_HOLD = 19,
                       E_WIN_IRQ = 20, E_WIN_HALT = 21, E_WIN_TRAP = 22;

    function automatic integer classify(input [31:0] w);
        reg [6:0] op; reg [2:0] f3; reg [11:0] f12;
        begin
            op = w[6:0]; f3 = w[14:12]; f12 = w[31:20];
            case (op)
                7'h03: classify = K_LOAD;
                7'h23: classify = K_STORE;
                7'h2f: classify = (w[31:27] == 5'b00010) ? K_LR : (w[31:27] == 5'b00011) ? K_SC : K_AMO;
                7'h0f: classify = (f3 == 3'd1) ? K_FENCEI : K_FENCE;
                7'h73: classify = (f3 != 3'd0)      ? K_CSR   :
                                  (f12 == 12'h302)  ? K_MRET  :
                                  (f12 == 12'h105)  ? K_WFI   :
                                  (f12 == 12'h000 || f12 == 12'h001) ? K_ECALL : K_ILLEGAL;
                7'h33: classify = (w[31:25] == 7'h01) ? K_MULDIV : K_ALU;
                7'h63: classify = K_BR_T;     // refined by the caller (taken / not taken)
                7'h6f: classify = K_JAL;
                7'h67: classify = K_JALR;
                7'h13, 7'h37, 7'h17, 7'h1b, 7'h3b: classify = K_ALU;
                default: classify = K_ILLEGAL;
            endcase
        end
    endfunction

    wire mem_armed_bp  = ex_mem_valid_r && ex_mem_mispredict_r && !ex_mem_trigger_hit_r && !ex_mem_pmp_if_fault_r;
    wire mem_armed     = resetn && !debug_mode && (mem_armed_bp || mem_ras_mispredict);
    integer kind_c;
    always @* begin
        kind_c = classify(ex_mem_instr_r);
        if (ex_mem_illegal_r) kind_c = K_ILLEGAL;
        if (kind_c == K_BR_T && !ex_mem_is_branch_taken_r) kind_c = K_BR_NT;
        if (mem_ras_mispredict) kind_c = K_RAS;
    end

    // events in the armed cycle (multi-hot)
    wire [NE-1:0] ev_now;
    assign ev_now[E_CLEAN]      = pc_redirect && redirect_from_mem && !core_mem_stall;
    assign ev_now[E_STALL]      = core_mem_stall;
    assign ev_now[E_WB_IRQ]     = wb_take_irq;
    assign ev_now[E_WB_SYNC]    = wb_take_sync_trap;
    assign ev_now[E_WB_DATA]    = wb_take_data_trap;
    assign ev_now[E_WB_MRET]    = ex_wb_valid_r && ex_wb_is_mret_r;
    assign ev_now[E_WB_DRET]    = ex_wb_valid_r && ex_wb_is_dret_r;
    assign ev_now[E_DBG_HALT]   = debug_halt_enter && !dcsr_step;
    assign ev_now[E_DBG_STEP]   = debug_halt_enter && dcsr_step;
    assign ev_now[E_WB_TRIG]    = wb_take_trigger;
    assign ev_now[E_WFI_ENTER]  = wfi_enter;
    assign ev_now[E_WFI_WAKE]   = wfi_sleep && wfi_wake;
    assign ev_now[E_DBG_RESUME] = debug_resume_redirect;
    assign ev_now[E_SELF_PMP]   = pmp_data_fault;
    assign ev_now[E_SELF_MISAL] = ex_mem_is_misaligned_r;
    assign ev_now[E_SELF_TRIG]  = mem_trigger_hit || ex_mem_trigger_hit_r;
    assign ev_now[E_IRQ_PEND]   = irq_pending && !wb_take_irq;
    assign ev_now[E_HALTREQ]    = dm_halt_req;
    assign ev_now[E_EBREAK_DBG] = wb_ebreak_debug_entry;
    assign ev_now[E_AMO_HOLD]   = amo_mem_hold;
    assign ev_now[E_WIN_IRQ]    = 1'b0;
    assign ev_now[E_WIN_HALT]   = 1'b0;
    assign ev_now[E_WIN_TRAP]   = 1'b0;

    // wrong-path window: 1..3 cycles after a MEM-level redirect actually fired
    reg [1:0] win_cnt; integer win_kind;
    wire win_open = (win_cnt != 2'd0);

    // non-branch predicted taken, observed at EX (the "injection" side)
    integer ex_kind_c;
    always @* ex_kind_c = classify(if_ex_instr);

    // ------------------------------------------------------------- coverage
    covergroup cg_spec_x_event with function sample(int k, int e);
        option.per_instance = 1;
        option.name = "spec_x_event";
        cp_kind: coverpoint k {
            bins br_taken = {K_BR_T}; bins br_not_taken = {K_BR_NT}; bins jal = {K_JAL};
            bins jalr = {K_JALR}; bins ras = {K_RAS}; bins alu = {K_ALU}; bins load = {K_LOAD};
            bins store = {K_STORE}; bins amo = {K_AMO}; bins lr = {K_LR}; bins sc = {K_SC};
            bins csr = {K_CSR}; bins fence = {K_FENCE}; bins fence_i = {K_FENCEI};
            bins mret = {K_MRET}; bins ecall_ebreak = {K_ECALL}; bins wfi = {K_WFI};
            bins muldiv = {K_MULDIV}; bins illegal = {K_ILLEGAL};
        }
        cp_event: coverpoint e {
            bins clean = {E_CLEAN}; bins mem_stall = {E_STALL}; bins wb_irq = {E_WB_IRQ};
            bins wb_sync_trap = {E_WB_SYNC}; bins wb_data_trap = {E_WB_DATA}; bins wb_mret = {E_WB_MRET};
            bins wb_dret = {E_WB_DRET}; bins dbg_halt = {E_DBG_HALT}; bins dbg_step = {E_DBG_STEP};
            bins wb_trigger = {E_WB_TRIG}; bins wfi_enter = {E_WFI_ENTER}; bins wfi_wake = {E_WFI_WAKE};
            bins dbg_resume = {E_DBG_RESUME}; bins self_pmp = {E_SELF_PMP}; bins self_misalign = {E_SELF_MISAL};
            bins self_trigger = {E_SELF_TRIG}; bins irq_pending = {E_IRQ_PEND}; bins haltreq = {E_HALTREQ};
            bins ebreak_dbg = {E_EBREAK_DBG}; bins amo_hold = {E_AMO_HOLD};
            bins win_irq = {E_WIN_IRQ}; bins win_halt = {E_WIN_HALT}; bins win_trap = {E_WIN_TRAP};
        }
        kind_x_event: cross cp_kind, cp_event;
    endgroup

    covergroup cg_pred_nonbranch with function sample(int k);
        option.per_instance = 1;
        option.name = "pred_taken_at_ex";
        cp_kind: coverpoint k {
            bins alu = {K_ALU}; bins load = {K_LOAD}; bins store = {K_STORE}; bins amo = {K_AMO};
            bins lr = {K_LR}; bins sc = {K_SC}; bins csr = {K_CSR}; bins fence = {K_FENCE};
            bins fence_i = {K_FENCEI}; bins mret = {K_MRET}; bins ecall_ebreak = {K_ECALL};
            bins wfi = {K_WFI}; bins muldiv = {K_MULDIV}; bins illegal = {K_ILLEGAL};
            bins branch = {K_BR_T}; bins jal = {K_JAL}; bins jalr = {K_JALR};
        }
    endgroup

    cg_spec_x_event   cg_x  = new();
    cg_pred_nonbranch cg_ex = new();

    longint unsigned hits [0:NK-1][0:NE-1];
    longint unsigned ex_hits [0:NK-1];
    longint unsigned armed_cycles = 0;
    integer i, j;
    initial begin
        for (i = 0; i < NK; i = i + 1) begin
            ex_hits[i] = 0;
            for (j = 0; j < NE; j = j + 1) hits[i][j] = 0;
        end
        win_cnt = 0; win_kind = 0;
    end

    always @(posedge clk) begin
        if (!resetn) begin
            win_cnt <= 2'd0;
        end else begin
            if (mem_armed) begin
                armed_cycles = armed_cycles + 1;
                for (j = 0; j < E_WIN_IRQ; j = j + 1)
                    if (ev_now[j]) begin hits[kind_c][j] = hits[kind_c][j] + 1; cg_x.sample(kind_c, j); end
            end
            if (win_open) begin
                if (wb_take_irq)                           begin hits[win_kind][E_WIN_IRQ]  = hits[win_kind][E_WIN_IRQ] + 1;  cg_x.sample(win_kind, E_WIN_IRQ);  end
                if (debug_halt_enter)                      begin hits[win_kind][E_WIN_HALT] = hits[win_kind][E_WIN_HALT] + 1; cg_x.sample(win_kind, E_WIN_HALT); end
                if (wb_take_sync_trap || wb_take_data_trap) begin hits[win_kind][E_WIN_TRAP] = hits[win_kind][E_WIN_TRAP] + 1; cg_x.sample(win_kind, E_WIN_TRAP); end
            end
            if (mem_armed && pc_redirect && redirect_from_mem && !core_mem_stall) begin
                win_cnt  <= 2'd3;
                win_kind <= kind_c;
            end else if (win_open) win_cnt <= win_cnt - 2'd1;
            if (if_ex_valid && if_ex_pred_taken && !debug_mode) begin
                ex_hits[ex_kind_c] = ex_hits[ex_kind_c] + 1;
                cg_ex.sample(ex_kind_c);
            end
        end
    end

    import "DPI-C" function string getenv(input string name);
    final begin : dump
        integer fd;
        string fn, role, scope;
        fn = getenv("SPEC_COV_FILE");   // e.g. one shared file per suite run
        if (fn.len() == 0) fn = "spec_cross_cov.tsv";
        void'($value$plusargs("SPEC_COV_FILE=%s", fn));
        // one self-contained line per cell (several simulations may append to one file):
        //   x|ex  <role m=main s=shadow>  kind  event|-  hits
        scope =$sformatf("%m");
        role = "m";
        for (i = 0; i + 8 <= scope.len(); i = i + 1)
            if (scope.substr(i, i + 7) == "u_shadow") role = "s";
        fd = $fopen(fn, "a");
        if (fd != 0) begin
            $fdisplay(fd, "armed\t%s\t-\t-\t%0d", role, armed_cycles);
            for (i = 0; i < NK; i = i + 1) begin
                if (ex_hits[i] != 0) $fdisplay(fd, "ex\t%s\t%0d\t-\t%0d", role, i, ex_hits[i]);
                for (j = 0; j < NE; j = j + 1)
                    if (hits[i][j] != 0) $fdisplay(fd, "x\t%s\t%0d\t%0d\t%0d", role, i, j, hits[i][j]);
            end
            $fclose(fd);
        end
    end
endmodule

bind core spec_cross_cov_observer u_spec_cross_cov (
    .clk(clk), .resetn(resetn),
    .ex_mem_valid_r(ex_mem_valid_r), .ex_mem_instr_r(ex_mem_instr_r), .ex_mem_mispredict_r(ex_mem_mispredict_r),
    .ex_mem_is_branch_taken_r(ex_mem_is_branch_taken_r), .ex_mem_trigger_hit_r(ex_mem_trigger_hit_r),
    .ex_mem_pmp_if_fault_r(ex_mem_pmp_if_fault_r), .ex_mem_is_misaligned_r(ex_mem_is_misaligned_r),
    .ex_mem_illegal_r(ex_mem_illegal_r), .mem_ras_mispredict(mem_ras_mispredict), .mem_trigger_hit(mem_trigger_hit),
    .pmp_data_fault(pmp_data_fault), .amo_mem_hold(amo_mem_hold), .core_mem_stall(core_mem_stall),
    .pc_redirect(pc_redirect), .redirect_from_mem(redirect_from_mem),
    .if_ex_valid(if_ex_valid), .if_ex_instr(if_ex_instr), .if_ex_pred_taken(if_ex_pred_taken),
    .wb_take_irq(wb_take_irq), .wb_take_sync_trap(wb_take_sync_trap), .wb_take_data_trap(wb_take_data_trap),
    .wb_take_trigger(wb_take_trigger), .wb_ebreak_debug_entry(wb_ebreak_debug_entry),
    .ex_wb_valid_r(ex_wb_valid_r), .ex_wb_is_mret_r(ex_wb_is_mret_r), .ex_wb_is_dret_r(ex_wb_is_dret_r),
    .debug_mode(debug_mode), .debug_halt_enter(debug_halt_enter), .dcsr_step(dcsr_step),
    .debug_resume_redirect(debug_resume_redirect), .wfi_enter(wfi_enter), .wfi_sleep(wfi_sleep), .wfi_wake(wfi_wake),
    .irq_pending(irq_pending), .dm_halt_req(dm_halt_req)
);

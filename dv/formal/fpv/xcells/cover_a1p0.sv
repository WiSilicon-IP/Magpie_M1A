// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module unr_props(input wire clk, input wire resetn);
  wire ex_mem_valid_r = fv_core.u_core.ex_mem_valid_r;
  wire [31:0] ex_mem_instr_r = fv_core.u_core.ex_mem_instr_r;
  wire ex_mem_mispredict_r = fv_core.u_core.ex_mem_mispredict_r;
  wire ex_mem_is_branch_taken_r = fv_core.u_core.ex_mem_is_branch_taken_r;
  wire ex_mem_trigger_hit_r = fv_core.u_core.ex_mem_trigger_hit_r;
  wire ex_mem_pmp_if_fault_r = fv_core.u_core.ex_mem_pmp_if_fault_r;
  wire ex_mem_is_misaligned_r = fv_core.u_core.ex_mem_is_misaligned_r;
  wire ex_mem_illegal_r = fv_core.u_core.ex_mem_illegal_r;
  wire mem_ras_mispredict = fv_core.u_core.mem_ras_mispredict;
  wire mem_trigger_hit = fv_core.u_core.mem_trigger_hit;
  wire pmp_data_fault = fv_core.u_core.pmp_data_fault;
  wire amo_mem_hold = fv_core.u_core.amo_mem_hold;
  wire core_mem_stall = fv_core.u_core.core_mem_stall;
  wire pc_redirect = fv_core.u_core.pc_redirect;
  wire redirect_from_mem = fv_core.u_core.redirect_from_mem;
  wire if_ex_valid = fv_core.u_core.if_ex_valid;
  wire [31:0] if_ex_instr = fv_core.u_core.if_ex_instr;
  wire if_ex_pred_taken = fv_core.u_core.if_ex_pred_taken;
  wire wb_take_irq = fv_core.u_core.wb_take_irq;
  wire wb_take_sync_trap = fv_core.u_core.wb_take_sync_trap;
  wire wb_take_data_trap = fv_core.u_core.wb_take_data_trap;
  wire wb_take_trigger = fv_core.u_core.wb_take_trigger;
  wire wb_ebreak_debug_entry = fv_core.u_core.wb_ebreak_debug_entry;
  wire ex_wb_valid_r = fv_core.u_core.ex_wb_valid_r;
  wire ex_wb_is_mret_r = fv_core.u_core.ex_wb_is_mret_r;
  wire ex_wb_is_dret_r = fv_core.u_core.ex_wb_is_dret_r;
  wire debug_mode = fv_core.u_core.debug_mode;
  wire debug_halt_enter = fv_core.u_core.debug_halt_enter;
  wire dcsr_step = fv_core.u_core.dcsr_step;
  wire debug_resume_redirect = fv_core.u_core.debug_resume_redirect;
  wire wfi_enter = fv_core.u_core.wfi_enter;
  wire wfi_sleep = fv_core.u_core.wfi_sleep;
  wire wfi_wake = fv_core.u_core.wfi_wake;
  wire irq_pending = fv_core.u_core.irq_pending;
  wire dm_halt_req = fv_core.u_core.dm_halt_req;
  localparam integer K_BR_T=0, K_BR_NT=1, K_JAL=2, K_JALR=3, K_RAS=4, K_ALU=5, K_LOAD=6, K_STORE=7, K_AMO=8, K_LR=9, K_SC=10, K_CSR=11, K_FENCE=12, K_FENCEI=13, K_MRET=14, K_ECALL=15, K_WFI=16, K_MULDIV=17, K_ILLEGAL=18, E_CLEAN=0, E_STALL=1, E_WB_IRQ=2, E_WB_SYNC=3, E_WB_DATA=4, E_WB_MRET=5, E_WB_DRET=6, E_DBG_HALT=7, E_DBG_STEP=8, E_WB_TRIG=9, E_WFI_ENTER=10, E_WFI_WAKE=11, E_DBG_RESUME=12, E_SELF_PMP=13, E_SELF_MISAL=14, E_SELF_TRIG=15, E_IRQ_PEND=16, E_HALTREQ=17, E_EBREAK_DBG=18, E_AMO_HOLD=19, E_WIN_IRQ=20, E_WIN_HALT=21, E_WIN_TRAP=22;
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
  wire mem_armed_bp = ex_mem_valid_r && ex_mem_mispredict_r && !ex_mem_trigger_hit_r && !ex_mem_pmp_if_fault_r;
  wire mem_armed = resetn && !debug_mode && (mem_armed_bp || mem_ras_mispredict);
  integer kind_c;
  always @* begin
    kind_c = classify(ex_mem_instr_r);
    if (ex_mem_illegal_r) kind_c = K_ILLEGAL;
    if (kind_c == K_BR_T && !ex_mem_is_branch_taken_r) kind_c = K_BR_NT;
    if (mem_ras_mispredict) kind_c = K_RAS;
  end
  reg [1:0] win_cnt = 0;
  integer win_kind = 0;
  wire win_open = win_cnt != 0;
  always @(posedge clk) begin
    if (!resetn) win_cnt <= 0;
    else if (mem_armed && pc_redirect && redirect_from_mem && !core_mem_stall) begin
      win_cnt <= 3; win_kind <= kind_c;
    end else if (win_open) win_cnt <= win_cnt - 1;
  end
  X31_amo_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (wb_take_irq));
  X32_amo_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (wb_take_sync_trap));
  X33_amo_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (wb_take_data_trap));
  X34_amo_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X35_amo_dbg_halt: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (debug_halt_enter && !dcsr_step));
  X36_amo_dbg_step: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (debug_halt_enter && dcsr_step));
  X37_amo_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (wfi_enter));
  X39_amo_self_trigger: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (mem_trigger_hit || ex_mem_trigger_hit_r));
  X40_amo_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (irq_pending && !wb_take_irq));
  X41_amo_haltreq: cover property (@(posedge clk) mem_armed && (kind_c == K_AMO) && (dm_halt_req));
  X42_amo_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_AMO) && wb_take_irq);
  X43_amo_win_halt: cover property (@(posedge clk) resetn && win_open && (win_kind == K_AMO) && debug_halt_enter);
  X44_lr_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (wb_take_irq));
  X45_lr_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (wb_take_sync_trap));
  X46_lr_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (wb_take_data_trap));
  X47_lr_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X48_lr_dbg_halt: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (debug_halt_enter && !dcsr_step));
  X49_lr_dbg_step: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (debug_halt_enter && dcsr_step));
  X50_lr_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (wfi_enter));
  X52_lr_self_trigger: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (mem_trigger_hit || ex_mem_trigger_hit_r));
  X53_lr_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (irq_pending && !wb_take_irq));
  X54_lr_haltreq: cover property (@(posedge clk) mem_armed && (kind_c == K_LR) && (dm_halt_req));
  X55_lr_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_LR) && wb_take_irq);
  X56_lr_win_halt: cover property (@(posedge clk) resetn && win_open && (win_kind == K_LR) && debug_halt_enter);
  X57_sc_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (wb_take_irq));
  X58_sc_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (wb_take_sync_trap));
  X59_sc_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (wb_take_data_trap));
  X60_sc_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X61_sc_dbg_halt: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (debug_halt_enter && !dcsr_step));
  X62_sc_dbg_step: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (debug_halt_enter && dcsr_step));
  X63_sc_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (wfi_enter));
  X65_sc_self_trigger: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (mem_trigger_hit || ex_mem_trigger_hit_r));
  X66_sc_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (irq_pending && !wb_take_irq));
  X67_sc_haltreq: cover property (@(posedge clk) mem_armed && (kind_c == K_SC) && (dm_halt_req));
  X68_sc_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_SC) && wb_take_irq);
  X69_sc_win_halt: cover property (@(posedge clk) resetn && win_open && (win_kind == K_SC) && debug_halt_enter);
endmodule

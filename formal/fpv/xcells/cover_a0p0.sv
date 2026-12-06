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
  X0_br_taken_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_T) && (wb_take_sync_trap));
  X1_br_taken_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_T) && (wb_take_data_trap));
  X2_br_taken_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_T) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X3_br_taken_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_T) && (wfi_enter));
  X4_br_taken_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_BR_T) && (wb_take_sync_trap || wb_take_data_trap));
  X5_br_not_taken_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_NT) && (wb_take_sync_trap));
  X6_br_not_taken_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_NT) && (wb_take_data_trap));
  X7_br_not_taken_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_NT) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X8_br_not_taken_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_BR_NT) && (wfi_enter));
  X9_br_not_taken_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_BR_NT) && (wb_take_sync_trap || wb_take_data_trap));
  X10_jal_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_JAL) && (wb_take_sync_trap));
  X11_jal_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_JAL) && (wfi_enter));
  X12_jal_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_JAL) && (wb_take_sync_trap || wb_take_data_trap));
  X13_jalr_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_JALR) && (wb_take_sync_trap));
  X14_jalr_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_JALR) && (wb_take_data_trap));
  X15_jalr_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_JALR) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X16_jalr_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_JALR) && (wfi_enter));
  X17_jalr_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_JALR) && (wb_take_sync_trap || wb_take_data_trap));
  X18_ras_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_RAS) && (wb_take_sync_trap));
  X19_ras_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_RAS) && (wb_take_data_trap));
  X20_ras_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_RAS) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X21_ras_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_RAS) && (wfi_enter));
  X22_ras_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_RAS) && (wb_take_sync_trap || wb_take_data_trap));
  X23_alu_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_ALU) && (wb_take_sync_trap || wb_take_data_trap));
  X24_load_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_LOAD) && (wb_take_sync_trap));
  X25_load_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_LOAD) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X26_load_self_trigger: cover property (@(posedge clk) mem_armed && (kind_c == K_LOAD) && (mem_trigger_hit || ex_mem_trigger_hit_r));
  X27_store_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_STORE) && (wb_take_sync_trap));
  X28_store_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_STORE) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X29_store_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_STORE) && (wfi_enter));
  X30_store_self_trigger: cover property (@(posedge clk) mem_armed && (kind_c == K_STORE) && (mem_trigger_hit || ex_mem_trigger_hit_r));
  X70_csr_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_CSR) && (wfi_enter));
  X71_csr_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_CSR) && (wb_take_sync_trap || wb_take_data_trap));
  X72_fence_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (wb_take_irq));
  X73_fence_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (wb_take_sync_trap));
  X74_fence_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (wb_take_data_trap));
  X75_fence_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X76_fence_dbg_halt: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (debug_halt_enter && !dcsr_step));
  X77_fence_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (wfi_enter));
  X78_fence_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (irq_pending && !wb_take_irq));
  X79_fence_haltreq: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCE) && (dm_halt_req));
  X80_fence_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_FENCE) && wb_take_irq);
  X81_fence_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_FENCE) && (wb_take_sync_trap || wb_take_data_trap));
  X82_fence_i_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCEI) && (wb_take_irq));
  X83_fence_i_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCEI) && (wb_take_sync_trap));
  X84_fence_i_dbg_halt: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCEI) && (debug_halt_enter && !dcsr_step));
  X85_fence_i_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCEI) && (irq_pending && !wb_take_irq));
  X86_fence_i_haltreq: cover property (@(posedge clk) mem_armed && (kind_c == K_FENCEI) && (dm_halt_req));
  X87_fence_i_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_FENCEI) && wb_take_irq);
  X88_fence_i_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_FENCEI) && (wb_take_sync_trap || wb_take_data_trap));
  X89_mret_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_MRET) && (wb_take_irq));
  X90_mret_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_MRET) && (wb_take_sync_trap));
  X91_mret_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_MRET) && (wb_take_data_trap));
  X92_mret_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_MRET) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X93_mret_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_MRET) && (wfi_enter));
  X94_mret_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_MRET) && (irq_pending && !wb_take_irq));
  X95_mret_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_MRET) && wb_take_irq);
  X96_mret_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_MRET) && (wb_take_sync_trap || wb_take_data_trap));
  X97_ecall_ebreak_clean: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (pc_redirect && redirect_from_mem && !core_mem_stall));
  X98_ecall_ebreak_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (wb_take_irq));
  X99_ecall_ebreak_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (wb_take_sync_trap));
  X100_ecall_ebreak_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (wb_take_data_trap));
  X101_ecall_ebreak_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X102_ecall_ebreak_dbg_halt: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (debug_halt_enter && !dcsr_step));
  X103_ecall_ebreak_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (wfi_enter));
  X104_ecall_ebreak_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (irq_pending && !wb_take_irq));
  X105_ecall_ebreak_haltreq: cover property (@(posedge clk) mem_armed && (kind_c == K_ECALL) && (dm_halt_req));
  X106_ecall_ebreak_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_ECALL) && wb_take_irq);
  X107_ecall_ebreak_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_ECALL) && (wb_take_sync_trap || wb_take_data_trap));
  X108_wfi_wb_irq: cover property (@(posedge clk) mem_armed && (kind_c == K_WFI) && (wb_take_irq));
  X109_wfi_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_WFI) && (wb_take_sync_trap));
  X110_wfi_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_WFI) && (wb_take_data_trap));
  X111_wfi_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_WFI) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X112_wfi_dbg_halt: cover property (@(posedge clk) mem_armed && (kind_c == K_WFI) && (debug_halt_enter && !dcsr_step));
  X113_wfi_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_WFI) && (wfi_enter));
  X114_wfi_irq_pending: cover property (@(posedge clk) mem_armed && (kind_c == K_WFI) && (irq_pending && !wb_take_irq));
  X115_wfi_win_irq: cover property (@(posedge clk) resetn && win_open && (win_kind == K_WFI) && wb_take_irq);
  X116_wfi_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_WFI) && (wb_take_sync_trap || wb_take_data_trap));
  X117_muldiv_wb_sync_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_MULDIV) && (wb_take_sync_trap));
  X118_muldiv_wb_data_trap: cover property (@(posedge clk) mem_armed && (kind_c == K_MULDIV) && (wb_take_data_trap));
  X119_muldiv_wb_mret: cover property (@(posedge clk) mem_armed && (kind_c == K_MULDIV) && (ex_wb_valid_r && ex_wb_is_mret_r));
  X120_muldiv_wfi_enter: cover property (@(posedge clk) mem_armed && (kind_c == K_MULDIV) && (wfi_enter));
  X121_muldiv_win_trap: cover property (@(posedge clk) resetn && win_open && (win_kind == K_MULDIV) && (wb_take_sync_trap || wb_take_data_trap));
endmodule

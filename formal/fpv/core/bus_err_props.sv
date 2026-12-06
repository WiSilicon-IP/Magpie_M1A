// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// bus_err_props.sv — HSR-CPU-05 (R10): precise access faults from bus error responses.
// Instantiated in fv_core when FV_BUS_ERR is defined (job core_buserr_a<A>p<P>, BUS_ERR_EN=1,
// i_mem_err / d_mem_err are free inputs). Hierarchical references need read_slang.
//   F01 a load / store in WB whose response carries an error takes the data trap and does
//       not write its destination register
//   F02 that trap reports load (5) or store (7) access fault unless a PMP fault or a
//       misaligned access already applies
//   F03 an instruction fetched with an error never retires and never writes a register
//   F04 an instruction fetched with an error never issues a data-bus access
//   F05 an AMO / LR / SC whose beat errored never writes its destination register
module bus_err_props (input wire clk, input wire resetn);
    `define C fv_core.u_core
    wire wb_err = `C.ex_wb_valid_r && `C.ex_wb_bus_acc_r && `C.d_err_in && !`C.ex_wb_is_amo_r &&
                  (`C.ex_wb_is_load_r || `C.ex_wb_is_store_r);
    always @(posedge clk) if (resetn) begin
        if (wb_err) begin
            F01: assert (`C.wb_take_data_trap && !`C.rfu_we);
        end
        if (wb_err && `C.wb_trap_enter && !`C.wb_take_sync_trap &&
            !`C.ex_wb_pmp_data_fault_r && !`C.ex_wb_is_misaligned_r) begin
            F02: assert (`C.wb_trap_cause == (`C.ex_wb_bus_wr_r ? 32'd7 : 32'd5));
        end
        if (`C.ex_wb_valid_r && `C.ex_wb_pmp_if_fault_r) begin
            F03: assert (!`C.wb_instr_retired && !`C.rfu_we);
        end
        if (`C.ex_mem_valid_r && `C.ex_mem_pmp_if_fault_r) begin
            F04: assert (!`C.d_mem_valid);
        end
        if (`C.ex_wb_valid_r && `C.ex_wb_is_amo_r && `C.ex_wb_pmp_data_fault_r) begin
            F05: assert (!`C.rfu_we);
        end
        // reachability
        K_F01: cover (wb_err && !`C.core_mem_stall);
        K_F03: cover (`C.ex_wb_valid_r && `C.ex_wb_pmp_if_fault_r && `C.wb_trap_enter);
    end
endmodule

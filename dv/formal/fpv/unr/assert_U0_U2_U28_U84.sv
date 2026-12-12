// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module unr_props(input wire clk, input wire resetn);
  always @(posedge clk) if (resetn) U0_core_L188_111011111111: assert (!(((((!fv_core.u_core.cur_at_high))) == 1'b1) && ((fv_core.u_core.is_comp_lo) == 1'b1) && ((((!fv_core.u_core.is_comp_hi))) == 1'b1) && ((((!fv_core.u_core.cross_assemble))) == 1'b0) && ((((!fv_core.u_core.stall))) == 1'b1) && ((((!fv_core.u_core.warmup))) == 1'b1) && ((((!fv_core.u_core.redirect_warmup))) == 1'b1) && ((((!fv_core.u_core.pc_redirect))) == 1'b1) && ((((!fv_core.u_core.core_mem_stall))) == 1'b1) && ((((!fv_core.u_core.debug_mode))) == 1'b1) && ((((!fv_core.u_core.bp_predict_taken))) == 1'b1) && ((((!fv_core.u_core.ras_predict_ret))) == 1'b1)));
  always @(posedge clk) if (resetn) U2_core_L197_10111111111: assert (!(((fv_core.u_core.cross_assemble) == 1'b1) && ((fv_core.u_core.cur_at_high) == 1'b0) && ((((!fv_core.u_core.is_comp_hi))) == 1'b1) && ((((!fv_core.u_core.stall))) == 1'b1) && ((((!fv_core.u_core.warmup))) == 1'b1) && ((((!fv_core.u_core.redirect_warmup))) == 1'b1) && ((((!fv_core.u_core.pc_redirect))) == 1'b1) && ((((!fv_core.u_core.core_mem_stall))) == 1'b1) && ((((!fv_core.u_core.debug_mode))) == 1'b1) && ((((!fv_core.u_core.bp_predict_taken))) == 1'b1) && ((((!fv_core.u_core.ras_predict_ret))) == 1'b1)));
  always @(posedge clk) if (resetn) U28_core_L738_10: assert (!(((fv_core.u_core.md_start) == 1'b1) && ((fv_core.u_core.id_md_is_div) == 1'b0)));
  always @(posedge clk) if (resetn) U84_core_L1306_10: assert (!(((fv_core.u_core.wb_trigger_pending) == 1'b1) && ((((!fv_core.u_core.wb_take_data_trap))) == 1'b0)));
endmodule

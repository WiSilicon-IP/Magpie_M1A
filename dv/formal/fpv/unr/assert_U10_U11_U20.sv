// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module unr_props(input wire clk, input wire resetn);
  always @(posedge clk) if (resetn) U10_core_L329_101: assert (!(((fv_core.u_core.at_cross_boundary) == 1'b1) && ((((!fv_core.u_core.warmup))) == 1'b0) && ((((!fv_core.u_core.core_mem_stall))) == 1'b1)));
  always @(posedge clk) if (resetn) U11_core_L365_01000: assert (!(((fv_core.u_core.debug_mode) == 1'b0) && ((fv_core.u_core.debug_halt_enter) == 1'b1) && ((fv_core.u_core.flush_if_next) == 1'b0) && ((fv_core.u_core.warmup) == 1'b0) && ((fv_core.u_core.redirect_warmup) == 1'b0)));
  always @(posedge clk) if (resetn) U20_core_L669_10: assert (!(((fv_core.u_core.ras_push_commit) == 1'b1) && ((((!fv_core.u_core.debug_mode))) == 1'b0)));
endmodule

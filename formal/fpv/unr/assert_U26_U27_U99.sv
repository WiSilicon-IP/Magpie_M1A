// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module unr_props(input wire clk, input wire resetn);
  always @(posedge clk) if (resetn) U26_core_L704_010: assert (!(((fv_core.u_core.pc_redirect) == 1'b0) && ((fv_core.u_core.debug_halt_enter) == 1'b1) && ((fv_core.u_core.debug_mode) == 1'b0)));
  always @(posedge clk) if (resetn) U27_core_L736_010: assert (!(((fv_core.u_core.pc_redirect) == 1'b0) && ((fv_core.u_core.debug_halt_enter) == 1'b1) && ((fv_core.u_core.debug_mode) == 1'b0)));
  always @(posedge clk) if (resetn) U99_core_L1326_010: assert (!(((fv_core.u_core.wb_trap_enter) == 1'b0) && ((fv_core.u_core.debug_halt_enter) == 1'b1) && ((fv_core.u_core.pc_redirect) == 1'b0)));
endmodule

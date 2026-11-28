// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module unr_props(input wire clk, input wire resetn);
  always @(posedge clk) if (resetn) U110_core_L1493_101: assert (!(((((!fv_core.u_core.ex_mem_trigger_hit_r))) == 1'b1) && ((fv_core.u_core.mem_trigger_hit) == 1'b0) && ((fv_core.u_core.mem_trigger_is_load) == 1'b1)));
  always @(posedge clk) if (resetn) U112_core_L1494_101: assert (!(((((!fv_core.u_core.ex_mem_trigger_hit_r))) == 1'b1) && ((fv_core.u_core.mem_trigger_hit) == 1'b0) && ((fv_core.u_core.mem_trigger_is_store) == 1'b1)));
endmodule

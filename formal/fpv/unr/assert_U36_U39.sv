// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module unr_props(input wire clk, input wire resetn);
  always @(posedge clk) if (resetn) U36_core_L819_01: assert (!((((fv_core.u_core.id_ls_funct3 == 3'b010)) == 1'b0) && (((fv_core.u_core.id_ls_funct3 == 3'b010)) == 1'b1)));
  always @(posedge clk) if (resetn) U37_core_L819_10: assert (!((((fv_core.u_core.id_ls_funct3 == 3'b010)) == 1'b1) && (((fv_core.u_core.id_ls_funct3 == 3'b010)) == 1'b0)));
  always @(posedge clk) if (resetn) U38_core_L819_01: assert (!((((fv_core.u_core.id_ls_funct3 == 3'b1)) == 1'b0) && (((fv_core.u_core.id_ls_funct3 == 3'b1)) == 1'b1)));
  always @(posedge clk) if (resetn) U39_core_L819_10: assert (!((((fv_core.u_core.id_ls_funct3 == 3'b1)) == 1'b1) && (((fv_core.u_core.id_ls_funct3 == 3'b1)) == 1'b0)));
endmodule

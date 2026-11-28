// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
module unr_props(input wire clk, input wire resetn);
  always @(posedge clk) if (resetn) U62_core_L949_01: assert (!((((fv_core.u_core.ex_mem_ls_funct3_r == 3'b010)) == 1'b0) && (((fv_core.u_core.ex_mem_ls_funct3_r == 3'b010)) == 1'b1)));
  always @(posedge clk) if (resetn) U63_core_L949_10: assert (!((((fv_core.u_core.ex_mem_ls_funct3_r == 3'b010)) == 1'b1) && (((fv_core.u_core.ex_mem_ls_funct3_r == 3'b010)) == 1'b0)));
  always @(posedge clk) if (resetn) U64_core_L949_01: assert (!((((fv_core.u_core.ex_mem_ls_funct3_r == 3'b1)) == 1'b0) && (((fv_core.u_core.ex_mem_ls_funct3_r == 3'b1)) == 1'b1)));
  always @(posedge clk) if (resetn) U65_core_L949_10: assert (!((((fv_core.u_core.ex_mem_ls_funct3_r == 3'b1)) == 1'b1) && (((fv_core.u_core.ex_mem_ls_funct3_r == 3'b1)) == 1'b0)));
endmodule

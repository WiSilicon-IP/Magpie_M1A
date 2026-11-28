// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// Single-event-upset injector for the LOCKSTEP=1 SoC testbench (smoke campaign).
//   +fi_t=<cycle> +fi_sel=<target> +fi_bit=<bit> +fi_idx=<array index>
// One bit of one register is flipped once, just after a clock edge.
// Targets 0..11 are in the main core, 12..19 in the shadow core, 20..21 in the
// lockstep delay lines. Targets 8..11 are branch-predictor state (expected safe).
`timescale 1ns/1ps
`define M  tb_magpie_soc.dut.u_cpu
`define S  tb_magpie_soc.dut.g_lockstep.u_lockstep.u_shadow
`define L  tb_magpie_soc.dut.g_lockstep.u_lockstep
module lockstep_fi;
    integer fi_t = -1, fi_sel = 0, fi_bit = 0, fi_idx = 1, cyc = 0;
    reg [31:0] m32;
    initial begin
        void'($value$plusargs("fi_t=%d", fi_t));
        void'($value$plusargs("fi_sel=%d", fi_sel));
        void'($value$plusargs("fi_bit=%d", fi_bit));
        void'($value$plusargs("fi_idx=%d", fi_idx));
    end
    always @(posedge tb_magpie_soc.clk) begin
        cyc <= cyc + 1;
        if (cyc == fi_t) begin
            #1;
            m32 = 32'h1 << (fi_bit % 32);
            case (fi_sel)
                0:  `M.u_core.u_ifu.pc_reg          = `M.u_core.u_ifu.pc_reg ^ m32;
                1:  `M.u_core.ex_mem_alu_result_r   = `M.u_core.ex_mem_alu_result_r ^ m32;
                2:  `M.u_core.u_rfu.regs[1 + fi_idx % 31] = `M.u_core.u_rfu.regs[1 + fi_idx % 31] ^ m32;
                3:  `M.u_core.ex_mem_store_wdata_r  = `M.u_core.ex_mem_store_wdata_r ^ m32;
                4:  `M.u_core.ex_mem_rd_idx_r       = `M.u_core.ex_mem_rd_idx_r ^ m32[4:0];
                5:  `M.u_core.ex_mem_pc_r           = `M.u_core.ex_mem_pc_r ^ m32;
                6:  `M.u_core.ex_mem_valid_r        = ~`M.u_core.ex_mem_valid_r;
                7:  `M.i_rdata_q                    = `M.i_rdata_q ^ m32;
                8:  `M.u_core.u_bp.target0[fi_idx % 32]  = `M.u_core.u_bp.target0[fi_idx % 32] ^ m32;
                9:  `M.u_core.u_bp.counter0[fi_idx % 32] = `M.u_core.u_bp.counter0[fi_idx % 32] ^ 2'b10;
                10: `M.u_core.u_bp.valid0[fi_idx % 32]   = ~`M.u_core.u_bp.valid0[fi_idx % 32];
                11: `M.u_core.u_bp.tag0[fi_idx % 32]     = `M.u_core.u_bp.tag0[fi_idx % 32] ^ m32[24:0];
                12: `S.u_core.u_ifu.pc_reg          = `S.u_core.u_ifu.pc_reg ^ m32;
                13: `S.u_core.ex_mem_alu_result_r   = `S.u_core.ex_mem_alu_result_r ^ m32;
                14: `S.u_core.u_rfu.regs[1 + fi_idx % 31] = `S.u_core.u_rfu.regs[1 + fi_idx % 31] ^ m32;
                15: `S.u_core.ex_mem_store_wdata_r  = `S.u_core.ex_mem_store_wdata_r ^ m32;
                16: `S.u_core.ex_mem_rd_idx_r       = `S.u_core.ex_mem_rd_idx_r ^ m32[4:0];
                17: `S.u_core.ex_mem_pc_r           = `S.u_core.ex_mem_pc_r ^ m32;
                18: `S.u_core.ex_mem_valid_r        = ~`S.u_core.ex_mem_valid_r;
                19: `S.i_rdata_q                    = `S.i_rdata_q ^ m32;
                20: `L.in_dly_n[0][fi_bit % 156]    = ~`L.in_dly_n[0][fi_bit % 156];
                21: `L.m_dly_n[1][fi_bit % 207]     = ~`L.m_dly_n[1][fi_bit % 207];
                default: ;
            endcase
            $display("FI_INJECT cyc=%0d sel=%0d bit=%0d idx=%0d", cyc, fi_sel, fi_bit, fi_idx);
        end
    end
endmodule

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// async_ready_props.sv — interrupt-acceptance ("async_ready") rule for rtl/core.v,
// bound into `core` and keyed on the core's own signal names (v1.3a, develop b6f0361).
// v1.3b-rc1 (5c68f78): + WFI halt term; WFI commits at entry, so an irq taken while asleep commits nothing.
// The 0021-0023 fixes and the v1.3b CSR rework will edit these terms: update the bind
// port list below together with core.v.
//
//   A01  wb_take_irq == ex_wb_valid_r && irq_pending && async_ready      (single acceptance point)
//   A02  wb_take_irq -> the WB instruction commits (epc rule: mepc = its npc, checked by C03)
//   A03  bounded response: an enabled, pending interrupt outside debug / single-step is taken
//        within IRQ_BOUND cycles (only with FV_FAIR: bounded memory stall, no debug traffic)
//   KAxx cover: each blocking term is reachable while an interrupt is pending (term-level covers)
//   KL<n> cover: acceptance latency n is reachable (worst-case latency search)
module async_ready_props #(
    parameter IRQ_BOUND = 40
) (
    input wire clk,
    input wire resetn,
    input wire wb_take_irq,
    input wire ex_wb_valid,
    input wire irq_pending,          // = irq_pending_raw && !debug_mode
    input wire debug_step_pending,
    input wire wb_instr_retired,
    // non-irq blocking terms (each one makes async_ready false)
    input wire t_illegal,            // ex_wb_illegal_r
    input wire t_dret_illegal,       // wb_dret_illegal
    input wire t_pmp_if_fault,       // ex_wb_pmp_if_fault_r
    input wire t_data_trap,          // wb_take_data_trap
    input wire t_trigger_pending,    // wb_trigger_pending
    input wire t_mem_stall,          // core_mem_stall
    input wire t_wb_csr_we,          // ex_wb_csr_we_r      (ERRATA-0004 WB hold)
    input wire t_wb_mret,            // ex_wb_is_mret_r     (ERRATA-0004 WB hold)
    input wire t_wb_dret,            // ex_wb_is_dret_r     (ERRATA-0004 WB hold)
    input wire t_amo_hold,           // AMO in MEM in STORE/DONE (ERRATA-0007)
    input wire t_wfi_halt,           // wfi_sleep && (dm_halt_req || debug_halt_pending)  (v1.3b WFI)
    input wire wfi_sleep             // WFI already retired at entry: no second commit on irq
);
    wire async_ready = !t_illegal && !t_dret_illegal && !t_pmp_if_fault && !t_data_trap &&
                       !t_trigger_pending && !t_mem_stall && !t_wb_csr_we && !t_wb_mret &&
                       !t_wb_dret && !t_amo_hold && !t_wfi_halt;

    always @* if (resetn) begin
        A01_irq_accept_is_async_ready: assert (wb_take_irq == (ex_wb_valid && irq_pending && async_ready));
        if (wb_take_irq) A02_irq_wb_instr_commits: assert (wb_instr_retired || wfi_sleep);
    end

    // latency counter: cycles an interrupt has been pending (and deliverable) without acceptance
    reg [7:0] lat;
    wire want = irq_pending && !debug_step_pending;
    always @(posedge clk)
        if (!resetn || !want || wb_take_irq) lat <= 8'd0;
        else if (lat != 8'hff) lat <= lat + 8'd1;

`ifdef FV_FAIR
    always @(posedge clk) if (resetn)
        A03_irq_bounded_response: assert (lat < IRQ_BOUND);
`endif

    always @(posedge clk) if (resetn && irq_pending && ex_wb_valid) begin
        KA01_blk_illegal:      cover (t_illegal);
        KA02_blk_dret_illegal: cover (t_dret_illegal);
        KA03_blk_pmp_if_fault: cover (t_pmp_if_fault);
        KA04_blk_data_trap:    cover (t_data_trap);
        KA05_blk_trigger:      cover (t_trigger_pending);
        KA06_blk_mem_stall:    cover (t_mem_stall);
        KA07_blk_wb_csr_we:    cover (t_wb_csr_we);
        KA08_blk_wb_mret:      cover (t_wb_mret);
        KA09_blk_wb_dret:      cover (t_wb_dret);
        KA10_blk_amo_hold:     cover (t_amo_hold);
        KA11_blk_wfi_halt:     cover (t_wfi_halt);
    end
    always @(posedge clk) if (resetn && wb_take_irq) begin
        KL04_latency_4:   cover (lat >= 8'd4);
        KL08_latency_8:   cover (lat >= 8'd8);
        KL16_latency_16:  cover (lat >= 8'd16);
        KL24_latency_24:  cover (lat >= 8'd24);
        KL32_latency_32:  cover (lat >= 8'd32);
    end
endmodule

bind core async_ready_props u_async_ready_props (
    .clk               (clk),
    .resetn            (resetn),
    .wb_take_irq       (wb_take_irq),
    .ex_wb_valid       (ex_wb_valid_r),
    .irq_pending       (irq_pending),
    .debug_step_pending(debug_step_pending),
    .wb_instr_retired  (wb_instr_retired),
    .t_illegal         (ex_wb_illegal_r),
    .t_dret_illegal    (wb_dret_illegal),
    .t_pmp_if_fault    (ex_wb_pmp_if_fault_r),
    .t_data_trap       (wb_take_data_trap),
    .t_trigger_pending (wb_trigger_pending),
    .t_mem_stall       (core_mem_stall),
    .t_wb_csr_we       (ex_wb_csr_we_r),
    .t_wb_mret         (ex_wb_is_mret_r),
    .t_wb_dret         (ex_wb_is_dret_r),
    .t_amo_hold        (ex_mem_valid_r && ex_mem_is_amo_r &&
                        ((amo_state == AMO_STORE) || (amo_state == AMO_DONE))),
    .t_wfi_halt        (wfi_sleep && (dm_halt_req || debug_halt_pending)),
    .wfi_sleep         (wfi_sleep)
);

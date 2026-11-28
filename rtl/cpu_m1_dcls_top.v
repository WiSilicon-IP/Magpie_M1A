// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// cpu_m1_dcls_top — Magpie_M1 CPU with optional dual-core lockstep (DCLS)
//
//   LOCKSTEP = 0 : the original single core. Only cpu_m1_top (u_main) is built;
//                  the lockstep pins are tied to their idle values.
//   LOCKSTEP = 1 : u_main + cpu_m1_lockstep (shadow core, delay lines, comparator).
//
// Clocks: clk is the main core clock (may be gated by the integrator for WFI),
// clk_free is the ungated clock, shadow_clk is clk_free gated with shadow_clk_en
// by the integrator's clock-gate cell (no technology cell is instantiated here).
// When the main clock is never gated, tie clk_en = 1 and shadow_clk = clk_free.
// =============================================================================

module cpu_m1_dcls_top #(
    parameter [31:0] RESET_PC        = 32'h0000_0000,
    parameter        RV32A           = 0,
    parameter        PMP_ENTRIES     = 0,
    parameter        PMP_GRANULARITY = 0,
    parameter [31:0] MIMPID          = 32'h0001_0300,
    parameter        LOCKSTEP        = 0,
    parameter integer LOCKSTEP_OFFSET = 2,
    parameter        SHADOW_BP       = 0
)(
    input             clk,
    input             resetn,
    input      [31:0] reset_pc,

    output            trap,
    output            core_wfi,

    output            ibus_req,
    output     [31:0] ibus_addr,
    input             ibus_ready,
    input      [31:0] ibus_rdata,

    output            dbus_req,
    output     [31:0] dbus_addr,
    output            dbus_we,
    output     [ 3:0] dbus_wstrb,
    output     [31:0] dbus_wdata,
    input             dbus_ready,
    input      [31:0] dbus_rdata,

    input             irq_external_pulse,
    input             mtip,
    input             msip,
    input             meip,

    input             dm_halt_req,
    input             dm_resume_req,
    output            dm_hart_halted,
    output            debug_mode,
    input             dm_acc_en,
    input             dm_acc_write,
    input      [15:0] dm_acc_regno,
    input      [31:0] dm_acc_wdata,
    output     [31:0] dm_acc_rdata,
    output            dm_acc_err,

    output     [31:0] dbg_pc,
    output     [31:0] dbg_instr,
    output     [ 2:0] dbg_state,

    // ---- lockstep (ignored / idle when LOCKSTEP = 0) ----
    input             clk_free,
    input             clk_en,
    input             shadow_clk,
    output            shadow_clk_en,
    input             test_mode_i,
    input             lockstep_selftest_i,
    input             lockstep_err_clr_i,
    output            lockstep_cmp_en_o,
    output     [ 1:0] lockstep_err_o,       // 2'b01 = no error
    output            lockstep_err_pulse_o
);

    wire        bp_pred_taken;
    wire [31:0] bp_pred_target;

    cpu_m1_top #(
        .RESET_PC(RESET_PC), .RV32A(RV32A), .PMP_ENTRIES(PMP_ENTRIES),
        .PMP_GRANULARITY(PMP_GRANULARITY), .MIMPID(MIMPID), .BP_EXTERNAL(0)
    ) u_main (
        .clk(clk), .resetn(resetn), .reset_pc(reset_pc),
        .trap(trap), .core_wfi(core_wfi),
        .ibus_req(ibus_req), .ibus_addr(ibus_addr), .ibus_ready(ibus_ready), .ibus_rdata(ibus_rdata),
        .dbus_req(dbus_req), .dbus_addr(dbus_addr), .dbus_we(dbus_we), .dbus_wstrb(dbus_wstrb),
        .dbus_wdata(dbus_wdata), .dbus_ready(dbus_ready), .dbus_rdata(dbus_rdata),
        .irq_external_pulse(irq_external_pulse), .mtip(mtip), .msip(msip), .meip(meip),
        .dm_halt_req(dm_halt_req), .dm_resume_req(dm_resume_req),
        .dm_hart_halted(dm_hart_halted), .debug_mode(debug_mode),
        .dm_acc_en(dm_acc_en), .dm_acc_write(dm_acc_write), .dm_acc_regno(dm_acc_regno),
        .dm_acc_wdata(dm_acc_wdata), .dm_acc_rdata(dm_acc_rdata), .dm_acc_err(dm_acc_err),
        .dbg_pc(dbg_pc), .dbg_instr(dbg_instr), .dbg_state(dbg_state),
        .bp_pred_taken_o(bp_pred_taken), .bp_pred_target_o(bp_pred_target),
        .bp_ext_taken_i(1'b0), .bp_ext_target_i(32'h0)
    );

    generate
    if (LOCKSTEP != 0) begin : g_lockstep
        cpu_m1_lockstep #(
            .RESET_PC(RESET_PC), .RV32A(RV32A), .PMP_ENTRIES(PMP_ENTRIES),
            .PMP_GRANULARITY(PMP_GRANULARITY), .MIMPID(MIMPID),
            .OFFSET(LOCKSTEP_OFFSET), .SHADOW_BP(SHADOW_BP)
        ) u_lockstep (
            .clk_i(clk_free), .shadow_clk_i(shadow_clk), .shadow_clk_en_o(shadow_clk_en),
            .resetn_i(resetn), .reset_pc_i(reset_pc), .main_clk_en_i(clk_en),
            .ibus_ready_i(ibus_ready), .ibus_rdata_i(ibus_rdata),
            .dbus_ready_i(dbus_ready), .dbus_rdata_i(dbus_rdata),
            .irq_external_pulse_i(irq_external_pulse), .mtip_i(mtip), .msip_i(msip), .meip_i(meip),
            .dm_halt_req_i(dm_halt_req), .dm_resume_req_i(dm_resume_req),
            .dm_acc_en_i(dm_acc_en), .dm_acc_write_i(dm_acc_write),
            .dm_acc_regno_i(dm_acc_regno), .dm_acc_wdata_i(dm_acc_wdata),
            .bp_pred_taken_i(bp_pred_taken), .bp_pred_target_i(bp_pred_target),
            .trap_i(trap), .core_wfi_i(core_wfi),
            .ibus_req_i(ibus_req), .ibus_addr_i(ibus_addr),
            .dbus_req_i(dbus_req), .dbus_addr_i(dbus_addr), .dbus_we_i(dbus_we),
            .dbus_wstrb_i(dbus_wstrb), .dbus_wdata_i(dbus_wdata),
            .dm_hart_halted_i(dm_hart_halted), .debug_mode_i(debug_mode),
            .dm_acc_rdata_i(dm_acc_rdata), .dm_acc_err_i(dm_acc_err),
            .dbg_pc_i(dbg_pc), .dbg_instr_i(dbg_instr), .dbg_state_i(dbg_state),
            .test_mode_i(test_mode_i), .selftest_i(lockstep_selftest_i), .err_clr_i(lockstep_err_clr_i),
            .cmp_en_o(lockstep_cmp_en_o), .err_o(lockstep_err_o), .err_pulse_o(lockstep_err_pulse_o)
        );
    end else begin : g_single
        assign shadow_clk_en        = 1'b0;
        assign lockstep_cmp_en_o    = 1'b0;
        assign lockstep_err_o       = 2'b01;
        assign lockstep_err_pulse_o = 1'b0;
    end
    endgenerate

endmodule

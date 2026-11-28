// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// SoC-level speculation x event coverage (lane/fault). Needs dv/cov/spec_cross_cov.sv in the
// same compile (uses its mem_armed / win_open state of the main core).
//   state : armed  = a MEM-level prediction recovery is pending in the main core
//           window = 1..3 cycles after such a recovery fired (wrong-path fetches in flight)
//   event : SBA access in progress, ECC corrected / uncorrectable, I-side / D-side bus
//           error response, watchdog reset request, safety reset request, lockstep
//           mismatch, PLIC external interrupt, system reset asserted
// Appends "soc  m  <state>  <event>  <hits>" lines to the same spec_cross_cov.tsv.
`timescale 1ns/1ps
module soc_spec_cov_observer (
    input clk,
    input armed, input window,
    input sb_busy, input mem_ce, input mem_ue,
    input ierr, input rerr, input berr,
    input wdt_rst, input safety_req, input lockstep_bad, input meip, input sys_rst_n
);
    import "DPI-C" function string getenv(input string name);
    localparam integer NE = 11;
    wire [NE-1:0] ev = {!sys_rst_n, meip, lockstep_bad, safety_req, wdt_rst, berr, rerr, ierr, mem_ue, mem_ce, sb_busy};
    longint unsigned hits [0:1][0:NE-1];
    integer i, j;
    initial for (i = 0; i < 2; i = i + 1) for (j = 0; j < NE; j = j + 1) hits[i][j] = 0;

    covergroup cg_soc_spec with function sample(int s, int e);
        option.per_instance = 1;
        cp_state: coverpoint s { bins armed = {0}; bins window = {1}; }
        cp_event: coverpoint e { bins sba = {0}; bins ecc_ce = {1}; bins ecc_ue = {2}; bins ibus_err = {3};
                                 bins dbus_rerr = {4}; bins dbus_berr = {5}; bins wdt_rst = {6}; bins safety_rst = {7};
                                 bins lockstep_err = {8}; bins meip = {9}; bins sys_reset = {10}; }
        state_x_event: cross cp_state, cp_event;
    endgroup
    cg_soc_spec cg = new();

    always @(posedge clk) begin
        for (j = 0; j < NE; j = j + 1) begin
            if (armed === 1'b1 && ev[j] === 1'b1)  begin hits[0][j] = hits[0][j] + 1; cg.sample(0, j); end
            if (window === 1'b1 && ev[j] === 1'b1) begin hits[1][j] = hits[1][j] + 1; cg.sample(1, j); end
        end
    end
    final begin : dump
        integer fd; string fn;
        fn = getenv("SPEC_COV_FILE"); if (fn.len() == 0) fn = "spec_cross_cov.tsv";
        void'($value$plusargs("SPEC_COV_FILE=%s", fn));
        fd = $fopen(fn, "a");
        if (fd != 0) begin
            $fdisplay(fd, "socseen\tm\t-\t-\t1");
            for (i = 0; i < 2; i = i + 1) for (j = 0; j < NE; j = j + 1)
                if (hits[i][j] != 0) $fdisplay(fd, "soc\tm\t%0d\t%0d\t%0d", i, j, hits[i][j]);
            $fclose(fd);
        end
    end
endmodule

bind magpie_soc_top soc_spec_cov_observer u_soc_spec_cov (
    .clk(clk),
    .armed(u_cpu.u_core.u_spec_cross_cov.mem_armed), .window(u_cpu.u_core.u_spec_cross_cov.win_open),
    .sb_busy(sb_busy), .mem_ce(mem_ce), .mem_ue(mem_ue), .ierr(ierr), .rerr(rerr), .berr(berr),
    .wdt_rst(wdt_rst), .safety_req((|safety_evt) && major_rst_en), .lockstep_bad(lockstep_bad),
    .meip(meip), .sys_rst_n(sys_rst_n)
);

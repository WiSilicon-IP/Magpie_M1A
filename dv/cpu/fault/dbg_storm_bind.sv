// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// Debug-halt storm (testbench only): random halt requests, single-steps and resumes on the
// core's debug-module interface, at random times relative to predictions, traps, interrupts
// and memory stalls. A halt / step / resume sequence is architecturally invisible (no
// program-buffer execution; dcsr is written only through abstract CSR access, prv = M,
// ebreakm = 0), so every self-checking or Spike-lockstep test must still pass.
//   DBG_STORM=<n>      env or +dbg_storm=<n>: request a halt with probability 1/n per cycle
//                      (0 = off, default)
//   DBG_STEP_PCT=<p>   percent of halts that single-step 1..3 instructions before resuming
//   DBG_SEED=<s>
// Closes the "debug halt / single-step x armed prediction recovery" cells of
// dv/cpu/cov/spec_cross_cov.sv. Overrides the SoC debug module when bound in a SoC build.
`timescale 1ns/1ns
module dbg_storm_ctl (
    input clk,
    input resetn,
    input debug_mode
);
    import "DPI-C" function string getenv(input string name);
    integer rate = 0, step_pct = 40, seed = 1, st = 0, wait_c = 0, steps = 0;
    integer n_halt = 0, n_step = 0, n_resume = 0, timeout = 0;
    reg halt_r = 0, resume_r = 0, acc_en_r = 0;
    reg [31:0] acc_wdata_r = 32'h3;
    string ev;
    localparam [15:0] DCSR = 16'h07b0;
    initial begin
        ev = getenv("DBG_STORM");    if (ev.len() != 0) rate = ev.atoi();
        ev = getenv("DBG_STEP_PCT"); if (ev.len() != 0) step_pct = ev.atoi();
        ev = getenv("DBG_SEED");     if (ev.len() != 0) seed = ev.atoi();
        void'($value$plusargs("dbg_storm=%d", rate));
        void'($value$plusargs("dbg_step_pct=%d", step_pct));
        void'($value$plusargs("dbg_seed=%d", seed));
        void'($urandom(seed + 1000));
        // never inside the lockstep shadow core: it must see exactly the main core's inputs
        // (use DBG_STORM in LOCKSTEP=0 builds; the comparator would flag the difference)
        begin : no_shadow
            string me; integer k;
            me = $sformatf("%m");
            for (k = 0; k + 8 <= me.len(); k = k + 1) if (me.substr(k, k + 7) == "u_shadow") rate = 0;
        end
        if (rate > 0) begin
            $display("DBG_STORM %m rate=%0d step_pct=%0d seed=%0d", rate, step_pct, seed);
            force core.dm_halt_req   = halt_r;
            force core.dm_resume_req = resume_r;
            force core.dm_acc_en     = acc_en_r;
            force core.dm_acc_write  = 1'b1;
            force core.dm_acc_regno  = DCSR;
            force core.dm_acc_wdata  = acc_wdata_r;
        end
    end
    // states: 0 run, 1 wait for halt, 2 halted (hold), 3 wait for step re-halt, 4 resume
    always @(negedge clk) if (rate > 0) begin
        resume_r <= 1'b0; acc_en_r <= 1'b0;
        if (!resetn) begin st <= 0; halt_r <= 1'b0; end
        else case (st)
            0: if (($urandom % rate) == 0) begin halt_r <= 1'b1; st <= 1; timeout <= 0; end
            1: if (debug_mode) begin
                   halt_r <= 1'b0; n_halt <= n_halt + 1; wait_c <= 1 + ($urandom % 6);
                   steps <= (($urandom % 100) < step_pct) ? 1 + ($urandom % 3) : 0; st <= 2;
               end else if (timeout > 5000) begin
                   $display("DBG_STORM_ERROR %m halt request not honoured in 5000 cycles");
                   halt_r <= 1'b0; st <= 0;
               end else timeout <= timeout + 1;
            2: if (wait_c > 0) wait_c <= wait_c - 1;
               else begin
                   // dcsr: prv = M (3), step as planned, stepie random, ebreakm 0
                   acc_wdata_r <= 32'h3 | ((steps > 0) ? 32'h4 : 32'h0) | ((($urandom % 4) == 0) ? 32'h800 : 32'h0);
                   acc_en_r <= 1'b1; st <= 4;
               end
            4: begin   // resume (one-cycle pulse) one cycle after the dcsr write
                   resume_r <= 1'b1; n_resume <= n_resume + 1;
                   st <= (steps > 0) ? 3 : 0; timeout <= 0;
               end
            3: if (!debug_mode) begin timeout <= 0; st <= 5; end
               else if (timeout > 50) begin st <= 4; end      // resume not taken yet: pulse again
               else timeout <= timeout + 1;
            5: if (debug_mode) begin        // step done, halted again
                   n_step <= n_step + 1; steps <= steps - 1; wait_c <= $urandom % 4; st <= 2;
               end else if (timeout > 20000) begin
                   $display("DBG_STORM_ERROR %m step did not re-halt in 20000 cycles");
                   st <= 0;
               end else timeout <= timeout + 1;
            default: st <= 0;
        endcase
    end
    final if (rate > 0) $display("DBG_STORM_SUMMARY %m halts=%0d steps=%0d resumes=%0d", n_halt, n_step, n_resume);
endmodule

bind core dbg_storm_ctl u_dbg_storm (.clk(clk), .resetn(resetn), .debug_mode(debug_mode));

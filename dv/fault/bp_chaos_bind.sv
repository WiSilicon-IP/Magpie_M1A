// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
//
// Run-time branch-predictor chaos (testbench only, no RTL define, no recompile).
//
// Same fault model as rtl/bp.v `BP_CHAOS (dcls lane), but bound from the testbench and
// controlled by plusargs, so one simv covers every rate and mode:
//   +bp_chaos=<rate>        about one cycle in <rate> gets a forced prediction (0 = off)
//   +bp_chaos_mode=<m>      0 taken   : predict taken to if_pc + random even offset (default)
//                                       (a target below address 0 is mirrored forward)
//                           1 flip    : invert the real prediction, keep its target
//                           2 never   : predictor disabled (always not taken, rate ignored)
//                           3 far     : taken to a random word-aligned target anywhere in
//                                       the low 256 KB (wrong-path fetch hits ROM, SRAM
//                                       holes and unmapped space -> I-side bus errors)
//                           4 back    : taken to if_pc - (0..254), never below 0. For core-level
//                                       testbenches whose memory is X outside the program
//                                       image: a wrong-path fetch of X poisons the simulation
//                                       (X-pessimism), which real silicon would not do.
//                                       Mode 0 "starves" there for that reason (also seen with
//                                       rtl/bp.v BP_CHAOS < ~10 and in fence_directed).
//                           5 targeted: env BP_CHAOS_PCS="pc,pc,..." always predicted taken
//                                       (to if_pc + BP_CHAOS_OFF, default 8) — directed
//                                       "this instruction is mispredicted" experiments
//   +bp_chaos_seed=<n>      $urandom seed for this instance (default 1)
// The prediction is a hint (ERRATA-0028 / formal C17): every test must give the same
// architectural result for every rate and mode.
`timescale 1ns/1ns

module bp_chaos_ctl (
    input        clk,
    input        resetn,
    input [31:0] if_pc,
    input        real_taken,
    input [31:0] real_target
);
    import "DPI-C" function string getenv(input string name);
    integer rate = 0, mode = 0, seed = 1, forced = 0;
    reg        hit = 1'b0;
    reg [31:0] off = 32'h0, rnd;
    string     ev;
    reg [31:0] tpc [0:7];
    integer    npc = 0, toff = 8;
    initial for (int q = 0; q < 8; q++) tpc[q] = 32'hffff_fff1;   // odd = never matches
    wire hit5 = resetn && (if_pc == tpc[0] || if_pc == tpc[1] || if_pc == tpc[2] || if_pc == tpc[3] ||
                           if_pc == tpc[4] || if_pc == tpc[5] || if_pc == tpc[6] || if_pc == tpc[7]);
    initial begin
        // plusargs win; the environment (BP_CHAOS, BP_CHAOS_MODE, BP_CHAOS_SEED) reaches
        // simv runs started by scripts that do not forward extra simulator options
        ev = getenv("BP_CHAOS");      if (ev.len() != 0) rate = ev.atoi();
        ev = getenv("BP_CHAOS_MODE"); if (ev.len() != 0) mode = ev.atoi();
        ev = getenv("BP_CHAOS_SEED"); if (ev.len() != 0) seed = ev.atoi();
        void'($value$plusargs("bp_chaos=%d", rate));
        void'($value$plusargs("bp_chaos_mode=%d", mode));
        void'($value$plusargs("bp_chaos_seed=%d", seed));
        rnd = $urandom(seed);
        // mode 5 (targeted): BP_CHAOS_PCS="hex,hex,..." (up to 8 PCs) are predicted taken on
        // every fetch, to if_pc + BP_CHAOS_OFF (default 8). Rate is ignored.
        ev = getenv("BP_CHAOS_PCS");
        if (mode == 5) begin : parse_pcs
            integer k, st; string tok;
            st = 0; npc = 0;
            for (k = 0; k <= ev.len(); k = k + 1)
                if (k == ev.len() || ev.getc(k) == ",") begin
                    tok = ev.substr(st, k - 1);
                    if (tok.len() != 0 && npc < 8) begin tpc[npc] = tok.atohex(); npc = npc + 1; end
                    st = k + 1;
                end
            ev = getenv("BP_CHAOS_OFF"); if (ev.len() != 0) toff = ev.atoi();
            $display("BP_CHAOS %m targeted mode: %0d PCs, offset %0d", npc, toff);
            force bp.bp_predict_taken  = hit5 | real_taken;
            force bp.bp_predict_target = hit5 ? (if_pc + toff) : real_target;
        end
        else if (rate > 0 || mode == 2) begin
            $display("BP_CHAOS %m rate=%0d mode=%0d seed=%0d", rate, mode, seed);
            if (mode == 1)
                force bp.bp_predict_taken = hit ? !real_taken : real_taken;
            else if (mode == 2)
                force bp.bp_predict_taken = 1'b0;
            else begin
                force bp.bp_predict_taken  = hit | real_taken;
                force bp.bp_predict_target = !hit ? real_target :
                                             (mode == 3) ? {14'h0, off[17:2], 2'b00} :
                                             (mode == 4) ? ((if_pc > {24'h0, off[7:0]}) ? (if_pc - {24'h0, off[7:0]}) : 32'h0) :
                                             (off[31] && if_pc < -off) ? (if_pc - off) : (if_pc + off);
            end
        end
    end
    always @(negedge clk) if (rate > 0) begin
        rnd = $urandom;
        hit <= resetn && ((rnd[15:0] % rate) == 0);
        off <= (mode == 3) ? {$urandom} : {{24{rnd[23]}}, rnd[23:17], 1'b0};
        if (hit) forced = forced + 1;
    end
    final if (rate > 0) $display("BP_CHAOS_SUMMARY %m forced_cycles=%0d", forced);
endmodule

bind bp bp_chaos_ctl u_bp_chaos (
    .clk(clk), .resetn(resetn), .if_pc(if_pc),
    .real_taken(predict_from_way0 | predict_from_way1),
    .real_target(rd_hit1 ? target1[rd_idx] : target0[rd_idx])
);

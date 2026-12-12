// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// Unit test of the v1.4 default branch predictor configuration (ADR-0031): direct-mapped,
// allocate only on a taken update. Four instances are checked every cycle against a golden
// model: 16 entries full tag (the default), 16 entries 12-bit tag, 8 entries full tag, and
// 16 entries full tag allocating on every update (ALLOC_ON_TAKEN = 0).
// tb_bp_unit.v keeps covering the 64-entry two-way configuration of v1.3b.
`timescale 1ns/1ps

module bp_dm_golden #(parameter integer ENTRIES = 16, TAG_BITS = 27, ALLOC_ON_TAKEN = 1) (
    input             clk, resetn,
    input      [31:0] if_pc,
    output            taken,
    output     [31:0] target,
    input             upd_valid,
    input      [31:0] upd_pc,
    input             upd_taken,
    input      [31:0] upd_target
);
    localparam integer IB = $clog2(ENTRIES);
    localparam integer FT = 31 - IB;
    localparam integer TW = (TAG_BITS <= 0 || TAG_BITS > FT) ? FT : TAG_BITS;
    reg          v [0:ENTRIES-1];
    reg [TW-1:0] t [0:ENTRIES-1];
    reg [31:0]   g [0:ENTRIES-1];
    reg [1:0]    c [0:ENTRIES-1];
    wire [IB-1:0] ri = if_pc[1 +: IB],  wi = upd_pc[1 +: IB];
    wire [TW-1:0] rt = if_pc[1+IB +: TW], wt = upd_pc[1+IB +: TW];
    wire rhit = v[ri] && t[ri] == rt;
    wire whit = v[wi] && t[wi] == wt;
    assign taken  = rhit && c[ri][1];
    assign target = g[ri];
    integer i;
    always @(posedge clk) begin
        if (!resetn) for (i = 0; i < ENTRIES; i = i + 1) begin v[i] <= 0; t[i] <= 0; g[i] <= 0; c[i] <= 2'b01; end
        else if (upd_valid && (whit || ALLOC_ON_TAKEN == 0 || upd_taken)) begin
            v[wi] <= 1'b1; t[wi] <= wt; g[wi] <= upd_target;
            if (whit) c[wi] <= upd_taken ? (c[wi] == 2'b11 ? 2'b11 : c[wi] + 2'd1) : (c[wi] == 2'b00 ? 2'b00 : c[wi] - 2'd1);
            else      c[wi] <= upd_taken ? 2'b10 : 2'b01;
        end
    end
endmodule

module tb_bp_dm_unit;
    reg clk = 0, resetn = 0;
    always #5 clk = ~clk;
    reg  [31:0] if_pc = 0, upd_pc = 0, upd_target = 0;
    reg         upd_valid = 0, upd_taken = 0;
    integer errors = 0, vectors = 0, n_taken = 0, n_alias = 0;

    // a small PC pool: same index with different tags, tags that alias under a 12-bit tag,
    // odd half-word PCs (RV32C) and far-apart addresses
    reg [31:0] pool [0:31];
    integer k;
    initial begin
        for (k = 0; k < 16; k = k + 1) pool[k] = 32'h0000_0100 + (k * 2);            // 16 neighbouring PCs
        for (k = 16; k < 24; k = k + 1) pool[k] = pool[k-16] + 32'h0000_0040 * (k - 15); // same index, other tag
        for (k = 24; k < 28; k = k + 1) pool[k] = pool[k-24] + 32'h0002_0000;          // equal low 12 tag bits
        for (k = 28; k < 32; k = k + 1) pool[k] = 32'hFFFF_F000 + (k * 6);
    end

    `define INST(NAME, E, T, A) \
        wire NAME``_dt, NAME``_gt; wire [31:0] NAME``_dtg, NAME``_gtg; \
        bp #(.ENTRIES(E), .WAYS(1), .TAG_BITS(T), .ALLOC_ON_TAKEN(A)) NAME``_dut (.clk(clk), .resetn(resetn), .if_pc(if_pc), \
            .bp_predict_taken(NAME``_dt), .bp_predict_target(NAME``_dtg), .upd_valid(upd_valid), .upd_pc(upd_pc), \
            .upd_taken(upd_taken), .upd_target(upd_target)); \
        bp_dm_golden #(.ENTRIES(E), .TAG_BITS(T), .ALLOC_ON_TAKEN(A)) NAME``_gold (.clk(clk), .resetn(resetn), .if_pc(if_pc), \
            .taken(NAME``_gt), .target(NAME``_gtg), .upd_valid(upd_valid), .upd_pc(upd_pc), .upd_taken(upd_taken), .upd_target(upd_target)); \
        always @(negedge clk) if (resetn) begin \
            if (NAME``_dt !== NAME``_gt || (NAME``_gt && NAME``_dtg !== NAME``_gtg)) begin \
                errors = errors + 1; \
                if (errors < 10) $display("FAIL %s pc=%h dut=%b/%h exp=%b/%h", `"NAME`", if_pc, NAME``_dt, NAME``_dtg, NAME``_gt, NAME``_gtg); \
            end \
        end
    `INST(d16,  16, 27, 1)
    `INST(p12,  16, 12, 1)
    `INST(d8,    8, 27, 1)
    `INST(a16,  16, 27, 0)

    always @(negedge clk) if (resetn) begin
        vectors = vectors + 1;
        if (d16_dt) n_taken = n_taken + 1;
        if (p12_dt && !d16_dt) n_alias = n_alias + 1;      // partial tag hit that the full tag rejects
    end

    integer n;
    initial begin
        repeat (3) @(posedge clk); resetn = 1;
        for (n = 0; n < 40000; n = n + 1) begin
            @(posedge clk); #1;
            if_pc      = pool[$urandom % 32];
            upd_valid  = ($urandom % 3) != 0;
            upd_pc     = pool[$urandom % 32];
            upd_taken  = ($urandom % 100) < 60;
            upd_target = {$urandom} & 32'hFFFF_FFFE;
            if (n == 20000) begin resetn = 0; @(posedge clk); #1; resetn = 1; end   // reset in the middle
        end
        @(posedge clk);
        if (n_taken < 2000) begin errors = errors + 1; $display("FAIL: too few taken predictions (%0d)", n_taken); end
        if (n_alias < 20)   begin errors = errors + 1; $display("FAIL: partial-tag aliasing never exercised (%0d)", n_alias); end
        if (errors == 0) $display("PASS: bp direct-mapped unit %0d vectors, %0d taken predictions, %0d partial-tag aliases", vectors, n_taken, n_alias);
        else             $display("FAIL: bp direct-mapped unit %0d errors in %0d vectors", errors, vectors);
        $finish;
    end
endmodule

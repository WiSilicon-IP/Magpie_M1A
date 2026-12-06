// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// tb_m1a3_debug.sv — debug smoke test of core (DEBUG_EN = 1) through the dm_* interface:
// halt / resume, abstract GPR / CSR access, single step, ebreak (dcsr.ebreakm), execute and load
// triggers (mcontrol6), halt during WFI, access error while running. Program: debug_smoke.S
// (linked at 0, symbol addresses passed as plusargs). Memory: req / gnt / in-order rvalid,
// +DLAT data latency.
// =============================================================================
`timescale 1ns / 1ns
module tb_m1a3_debug;
    reg clk = 1'b0, resetn = 1'b0;
    always #5 clk = ~clk;
    reg [31:0] mem [0:16383];
    reg [31:0] a_loop, a_brk, a_ldtest, a_wfiloop, a_data;
    integer dlat, errors = 0, cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;

    wire        i_req, d_req, d_we;
    wire [31:0] i_addr, d_addr, d_wdata;
    wire [ 3:0] d_be;
    reg         i_rvalid = 1'b0, d_rvalid = 1'b0;
    reg  [31:0] i_rdata = 32'h0, d_rdata = 32'h0;
    reg         dm_halt_req = 1'b0, dm_resume_req = 1'b0, dm_acc_en = 1'b0, dm_acc_write = 1'b0;
    reg  [15:0] dm_acc_regno = 16'h0;
    reg  [31:0] dm_acc_wdata = 32'h0;
    wire        dm_hart_halted, dm_acc_err;
    wire [31:0] dm_acc_rdata;

    core #(.RESET_PC(32'h0), .DEBUG_EN(1)) dut (
        .clk(clk), .resetn(resetn),
        .i_req(i_req), .i_addr(i_addr), .i_gnt(resetn), .i_rvalid(i_rvalid), .i_rdata(i_rdata), .i_err(1'b0),
        .d_req(d_req), .d_we(d_we), .d_be(d_be), .d_addr(d_addr), .d_wdata(d_wdata),
        .d_gnt(resetn), .d_rvalid(d_rvalid), .d_rdata(d_rdata), .d_err(1'b0),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .c_valid(), .c_pc(), .c_insn(), .c_rd(), .c_wdata(),
        .t_valid(), .t_pc(), .t_cause(), .t_stop(), .core_wfi(),
        .dm_halt_req(dm_halt_req), .dm_resume_req(dm_resume_req), .dm_hart_halted(dm_hart_halted),
        .dm_acc_en(dm_acc_en), .dm_acc_write(dm_acc_write), .dm_acc_regno(dm_acc_regno),
        .dm_acc_wdata(dm_acc_wdata), .dm_acc_rdata(dm_acc_rdata), .dm_acc_err(dm_acc_err));

    // memory: fetch responds next cycle; data after dlat extra cycles, in order
    reg [31:0] dq_data [0:15]; integer dq_t [0:15]; integer dq_h = 0, dq_n = 0, k;
    always @(posedge clk) begin
        i_rvalid <= resetn && i_req;
        i_rdata  <= mem[i_addr[15:2]];
        if (resetn && d_req) begin
            k = (dq_h + dq_n) % 16; dq_data[k] = mem[d_addr[15:2]]; dq_t[k] = cyc + dlat; dq_n = dq_n + 1;
            if (d_we) begin
                if (d_be[0]) mem[d_addr[15:2]][ 7: 0] = d_wdata[ 7: 0];
                if (d_be[1]) mem[d_addr[15:2]][15: 8] = d_wdata[15: 8];
                if (d_be[2]) mem[d_addr[15:2]][23:16] = d_wdata[23:16];
                if (d_be[3]) mem[d_addr[15:2]][31:24] = d_wdata[31:24];
            end
        end
        d_rvalid <= 1'b0;
        if (dq_n > 0 && dq_t[dq_h] <= cyc) begin
            d_rvalid <= 1'b1; d_rdata <= dq_data[dq_h]; dq_h = (dq_h + 1) % 16; dq_n = dq_n - 1;
        end
    end

    task check(input [255:0] what, input [31:0] got, input [31:0] exp);
        if (got !== exp) begin errors = errors + 1; $display("FAIL %0s: got %08x expected %08x", what, got, exp); end
        else $display("ok   %0s = %08x", what, got);
    endtask
    task acc(input write, input [15:0] regno, input [31:0] wdata, output [31:0] rdata, output err);
        @(negedge clk); dm_acc_en = 1'b1; dm_acc_write = write; dm_acc_regno = regno; dm_acc_wdata = wdata;
        #1 rdata = dm_acc_rdata; err = dm_acc_err;
        @(negedge clk); dm_acc_en = 1'b0; dm_acc_write = 1'b0;
    endtask
    reg [31:0] r; reg e;
    task rd(input [15:0] regno, output [31:0] v); acc(1'b0, regno, 32'h0, v, e); if (e) begin errors++; $display("FAIL access error %04x", regno); end endtask
    task wr(input [15:0] regno, input [31:0] v); acc(1'b1, regno, v, r, e); if (e) begin errors++; $display("FAIL access error %04x", regno); end endtask
    task halt;
        integer t; t = 0;
        @(negedge clk); dm_halt_req = 1'b1;
        while (!dm_hart_halted && t < 500) begin @(negedge clk); t = t + 1; end
        dm_halt_req = 1'b0;
        if (!dm_hart_halted) begin errors++; $display("FAIL: no halt"); end
    endtask
    task resume;
        @(negedge clk); dm_resume_req = 1'b1; @(negedge clk); dm_resume_req = 1'b0;
    endtask
    task wait_halt(input integer n);
        integer t; t = 0;
        while (!dm_hart_halted && t < n) begin @(negedge clk); t = t + 1; end
        if (!dm_hart_halted) begin errors++; $display("FAIL: no debug entry"); end
    endtask
    localparam [15:0] DCSR = 16'h07b0, DPC = 16'h07b1, TSEL = 16'h07a0, TD1 = 16'h07a1, TD2 = 16'h07a2;
    localparam [15:0] A0 = 16'h100a, A1 = 16'h100b;
    reg [31:0] a0_before, v, dpc_v;
    integer i;

    initial begin
        if (!$value$plusargs("DLAT=%d", dlat)) dlat = 0;
        void'($value$plusargs("LOOP=%h", a_loop));
        void'($value$plusargs("BRK=%h", a_brk));
        void'($value$plusargs("LDTEST=%h", a_ldtest));
        void'($value$plusargs("WFILOOP=%h", a_wfiloop));
        void'($value$plusargs("DATA=%h", a_data));
        for (i = 0; i < 16384; i = i + 1) mem[i] = 32'h0;
        $readmemh("prog.hex", mem);
        repeat (4) @(negedge clk); resetn = 1'b1;
        repeat (200) @(negedge clk);

        // access while running -> error
        acc(1'b0, A0, 32'h0, r, e); check("acc err while running", {31'h0, e}, 32'h1);

        // 1 halt request
        halt;
        rd(DCSR, v); check("halt dcsr.cause", {29'h0, v[8:6]}, 32'd3);
        check("halt dcsr.prv", {30'h0, v[1:0]}, 32'd3);
        rd(DPC, dpc_v);
        if (dpc_v != a_loop && dpc_v != a_loop + 4) begin errors++; $display("FAIL halt dpc %08x not in loop", dpc_v); end
        rd(A0, a0_before);
        if (a0_before == 0) begin errors++; $display("FAIL a0 did not count"); end
        wr(A0, 32'h1000); rd(A0, v); check("GPR write / read a0", v, 32'h1000);
        rd(16'h1000, v); check("x0 reads 0", v, 32'h0);
        rd(16'h0f14, v); check("mhartid", v, 32'h0);
        acc(1'b0, 16'h2000, 32'h0, r, e); check("unsupported regno err", {31'h0, e}, 32'h1);

        // 2 resume, run, halt again: a0 continued from 0x1000
        resume; repeat (50) @(negedge clk);
        check("running after resume", {31'h0, dm_hart_halted}, 32'h0);
        halt; rd(A0, v);
        if (v <= 32'h1000) begin errors++; $display("FAIL a0 %08x did not continue from 0x1000", v); end

        // 3 single step: each resume executes one instruction, cause 4
        rd(DCSR, v); wr(DCSR, v | 32'h4);
        wr(DPC, a_loop); wr(A0, 32'h0);
        resume; wait_halt(100);
        rd(DCSR, v); check("step cause", {29'h0, v[8:6]}, 32'd4);
        rd(DPC, v); check("step 1 dpc (after addi)", v, a_loop + 4);
        rd(A0, v); check("step 1 a0", v, 32'h1);
        resume; wait_halt(100);
        rd(DPC, v); check("step 2 dpc (after j)", v, a_loop);
        rd(A0, v); check("step 2 a0", v, 32'h1);
        resume; wait_halt(100);
        rd(A0, v); check("step 3 a0", v, 32'h2);
        rd(DCSR, v); wr(DCSR, v & ~32'h4);

        // 4 ebreak with dcsr.ebreakm: cause 1, dpc = the ebreak
        rd(DCSR, v); wr(DCSR, v | 32'h8000);
        wr(DPC, a_brk); resume; wait_halt(100);
        rd(DCSR, v); check("ebreak cause", {29'h0, v[8:6]}, 32'd1);
        rd(DPC, v); check("ebreak dpc", v, a_brk);
        rd(DCSR, v); wr(DCSR, v & ~32'h8000);

        // 5 execute trigger (slot 0) on loop: cause 2, dpc = loop, tdata1.hit set
        wr(TSEL, 32'h0); wr(TD1, 32'h6000_1044); wr(TD2, a_loop);
        rd(TD1, v); check("tdata1 readback", v & 32'hf000_f047, 32'h6000_1044);
        wr(DPC, a_loop + 4); resume; wait_halt(100);      // j loop -> addi at loop
        rd(DCSR, v); check("exec trigger cause", {29'h0, v[8:6]}, 32'd2);
        rd(DPC, v); check("exec trigger dpc", v, a_loop);
        wr(TD1, 32'h0);

        // 6 load trigger (slot 2) on data: halts before the load, a1 keeps 0x55
        wr(TSEL, 32'h2); wr(TD1, 32'h6000_1041); wr(TD2, a_data);
        wr(DPC, a_ldtest); resume; wait_halt(100);
        rd(DCSR, v); check("load trigger cause", {29'h0, v[8:6]}, 32'd2);
        rd(DPC, v); check("load trigger dpc", v, a_ldtest + 12);   // li a1 (1) + la t1 (2) -> lw
        rd(A1, v); check("load not executed (a1)", v, 32'h55);
        wr(TD1, 32'h0);

        // 7 halt during WFI: WFI completes, dpc = the instruction after it
        wr(DPC, a_wfiloop); resume; repeat (40) @(negedge clk);
        check("running in WFI", {31'h0, dm_hart_halted}, 32'h0);
        halt;
        rd(DCSR, v); check("wfi halt cause", {29'h0, v[8:6]}, 32'd3);
        rd(DPC, v); check("wfi halt dpc", v, a_wfiloop + 4);

        $display("%s debug smoke errors=%0d (DLAT=%0d)", errors == 0 ? "PASS" : "FAIL", errors, dlat);
        $finish;
    end
    initial begin #2000000; $display("FAIL: timeout"); $finish; end
endmodule

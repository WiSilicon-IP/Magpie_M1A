// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns / 1ns

module tb_bp_way1;
    reg [1:0] hit_read = 0, hit_predict = 0, hit_write = 0;
    reg         clk = 1'b0;
    reg         resetn = 1'b0;
    wire        dbg_dummy_halted;
    wire        dbg_dummy_mode;
    wire [31:0] dbg_dummy_acc_rdata;
    wire        dbg_dummy_acc_err;
    wire        trap;
    wire [31:0] i_mem_addr;
    wire        i_mem_en;
    reg  [31:0] i_mem_rdata;
    wire        d_mem_valid;
    wire [31:0] d_mem_addr;
    wire [31:0] d_mem_wdata;
    wire [ 3:0] d_mem_wstrb;
    reg  [31:0] d_mem_rdata;
    wire [31:0] dbg_pc;
    wire [31:0] dbg_instr;
    wire [ 2:0] dbg_state;

    localparam MEM_SIZE = 4096;
    reg [31:0] memory [0:MEM_SIZE-1];
    initial $readmemh("firmware.hex", memory);

    wire [11:0] i_word_idx = i_mem_addr[13:2];
    wire [11:0] d_word_idx = d_mem_addr[13:2];

    core #(.BTB_ENTRIES(64), .BTB_WAYS(2), .BTB_TAG_BITS(26), .BTB_ALLOC_ON_TAKEN(0)) dut (   // v1.3b-size BTB: this test covers way 1
        .clk                (clk),
        .resetn             (resetn),
        .trap               (trap),
        .mem_stall          (1'b0),
        .i_mem_addr         (i_mem_addr),
        .i_mem_en           (i_mem_en),
        .i_mem_rdata        (i_mem_rdata),
        .d_mem_valid        (d_mem_valid),
        .d_mem_addr         (d_mem_addr),
        .d_mem_wdata        (d_mem_wdata),
        .d_mem_wstrb        (d_mem_wstrb),
        .d_mem_rdata        (d_mem_rdata),
        .irq_external_pulse (1'b0),
        .mtip               (1'b0),
        .msip               (1'b0),
        .meip               (1'b0),
        .dm_halt_req        (1'b0),
        .dm_resume_req      (1'b0),
        .dm_hart_halted     (dbg_dummy_halted),
        .debug_mode_o       (dbg_dummy_mode),
        .dm_acc_en          (1'b0),
        .dm_acc_write       (1'b0),
        .dm_acc_regno       (16'h0),
        .dm_acc_wdata       (32'h0),
        .dm_acc_rdata       (dbg_dummy_acc_rdata),
        .dm_acc_err         (dbg_dummy_acc_err),
        .dbg_pc             (dbg_pc),
        .dbg_instr          (dbg_instr),
        .dbg_state          (dbg_state)
    );

    always #5 clk = ~clk;

    always @(posedge clk) begin
        if (i_mem_en) i_mem_rdata <= memory[i_word_idx];

        if (d_mem_valid) begin
            d_mem_rdata <= memory[d_word_idx];
            if (|d_mem_wstrb) begin
                if (d_mem_wstrb[0]) memory[d_word_idx][ 7: 0] <= d_mem_wdata[ 7: 0];
                if (d_mem_wstrb[1]) memory[d_word_idx][15: 8] <= d_mem_wdata[15: 8];
                if (d_mem_wstrb[2]) memory[d_word_idx][23:16] <= d_mem_wdata[23:16];
                if (d_mem_wstrb[3]) memory[d_word_idx][31:24] <= d_mem_wdata[31:24];
            end
        end
    end

    reg saw_terminal_store = 1'b0;
    always @(posedge clk) if (resetn && d_mem_valid && |d_mem_wstrb && d_mem_addr == 32'h10000000) begin
        if (d_mem_wstrb !== 4'hf || d_mem_wdata !== 32'h0000600d) $fatal(1, "bad terminal store");
        saw_terminal_store <= 1'b1;
    end

    integer trace_fd;
    integer commit_count;
    integer watchdog;
    reg [31:0] commit_instr;

    function [31:0] instr_at_pc;
        input [31:0] pc;
        reg [31:0] word0;
        reg [31:0] word1;
        reg [15:0] half0;
        begin
            word0 = memory[pc[13:2]];
            if (pc[1]) begin
                half0 = word0[31:16];
                if (half0[1:0] == 2'b11) begin
                    word1 = memory[pc[13:2] + 12'd1];
                    instr_at_pc = {word1[15:0], half0};
                end else begin
                    instr_at_pc = {16'h0, half0};
                end
            end else begin
                half0 = word0[15:0];
                if (half0[1:0] == 2'b11)
                    instr_at_pc = word0;
                else
                    instr_at_pc = {16'h0, half0};
            end
        end
    endfunction

    initial begin
        trace_fd = $fopen("dut_commit.trace", "w");
        if (trace_fd == 0) begin
            $display("FAIL: could not open dut_commit.trace");
            $fatal(1);
        end
        $fdisplay(trace_fd, "idx,pc,instr,rd,wdata");
        commit_count = 0;
        watchdog = 0;
    end

    always @(posedge clk) begin
        watchdog <= watchdog + 1;
        if (watchdog > 6000) begin
            $display("FAIL: watchdog timeout");
            $fatal(1);
        end

        // Through-trap variant: halt ONLY on ebreak (the end marker). ecall also asserts
        // ex_wb_illegal_r (generic sync-exception flag) but must flow to the handler, so we
        // key the stop on ex_wb_is_ebreak_r, not ex_wb_illegal_r.
        if (dut.ex_wb_valid_r && dut.ex_wb_is_ebreak_r) begin
            $display("[%0t ns] stop on ebreak pc=%08x commits=%0d",
                     $time, dut.ex_wb_pc_r, commit_count);
            if (!saw_terminal_store) $fatal(1, "terminal store missing");
            if (commit_count < 8) begin
                $display("FAIL: too few commits before ebreak");
                $fatal(1);
            end
            if (!(hit_read == 2'b11 && hit_predict == 2'b11 && hit_write == 2'b11)) $fatal(1, "way1 paths not exercised");
            $fclose(trace_fd);
            $display("PASS: DUT commit trace wrote %0d commits before ebreak", commit_count);
            $finish;
        end else if (dut.wb_instr_retired && !dut.ex_wb_illegal_r) begin
            
            commit_instr = instr_at_pc(dut.ex_wb_pc_r);
            
            $fdisplay(trace_fd, "%0d,%08x,%08x,%0d,%08x",
                      commit_count,
                      dut.ex_wb_pc_r,
                      (commit_instr[1:0] != 2'b11) ? {16'h0, commit_instr[15:0]} : commit_instr,
                      (dut.rfu_we && dut.rfu_wr_idx != 5'd0) ? dut.rfu_wr_idx : 5'd0,
                      (dut.rfu_we && dut.rfu_wr_idx != 5'd0) ? dut.rfu_wr_data : 32'h0);
            commit_count <= commit_count + 1;
        end
    end

    always @(posedge clk) if (resetn) begin
        hit_read[dut.u_bp.rd_hit1] <= 1'b1;
        hit_predict[dut.u_bp.predict_from_way1] <= 1'b1;
        hit_write[dut.u_bp.wr_hit1] <= 1'b1;
    end
    initial begin

        repeat (6) @(posedge clk);
        resetn = 1'b1;
    end
endmodule

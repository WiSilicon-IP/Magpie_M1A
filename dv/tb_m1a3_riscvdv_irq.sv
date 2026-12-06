// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns / 1ns
`include "def.vh"

module tb_m1a3_riscvdv_irq;
    localparam MEM_WORDS = 65536;
    localparam [31:0] ELF_BASE = 32'h00001000, IRQ_ACK = 32'h50000000;

    reg clk = 0, resetn = 0;
    always #5 clk = ~clk;
    initial begin
        repeat (6) @(posedge clk);
        resetn <= 1'b1;
    end

    reg [31:0] memory [0:MEM_WORDS-1], irq_scratch [0:1];
    function [15:0] word_index(input [31:0] addr);
        reg [31:0] offset;
        begin
            offset = addr >= ELF_BASE ? addr - ELF_BASE : addr;
            word_index = offset[17:2];
        end
    endfunction

    reg [4095:0] firmware_hex, trace_path, trap_trace_path, irq_trace_path;
    reg [31:0] stop_addr, dlat_rng;
    integer seed, max_cycles, stall_density, irq_density, irq_at_cycle;
    integer dlat_min, dlat_max, dlat_mode, debug_branch, debug_munit;
    integer debug_commit_start, debug_commit_end;
    integer trace_fd, trap_trace_fd, irq_trace_fd;
    integer watchdog = 0, commit_count = 0;
    reg tohost_seen = 0;

    reg msip = 0, mtip = 0, meip = 0, irq_external_pulse = 0;
    wire i_req, d_req, d_we, c_valid, t_valid;
    wire [31:0] i_addr, d_addr, d_wdata, c_pc, c_insn, c_wdata, t_pc, t_cause;
    wire [3:0] d_be;
    wire [4:0] c_rd;

    reg mem_stall = 0, pre_sampled = 0;
    integer stall_left = 0, stall_cycles = 0, pre_left = 0, post_cycles = 0;
    // One data response can be pending. A new request can be accepted on
    // the edge that consumes the old response.
    reg i_pending = 0, d_pending = 0;
    reg [31:0] i_data, d_data;
    integer post_left = 0;
    wire i_gnt = resetn && !mem_stall && post_left == 0;
    wire i_rvalid = i_pending && !mem_stall && post_left == 0;
    wire d_rvalid = d_pending && !mem_stall && post_left == 0;
    wire d_gnt = resetn && !mem_stall && (!d_pending || d_rvalid);
    wire d_accept = d_req && d_gnt;
    wire irq_mmio = d_addr >= IRQ_ACK && d_addr < IRQ_ACK + 24;

    core #(.RESET_PC(ELF_BASE)) dut (
        .clk(clk), .resetn(resetn),
        .i_req(i_req), .i_gnt(i_gnt), .i_addr(i_addr),
        .i_rvalid(i_rvalid), .i_rdata(i_rvalid ? i_data : 32'h0),
        .d_req(d_req), .d_gnt(d_gnt), .d_we(d_we), .d_be(d_be),
        .d_addr(d_addr), .d_wdata(d_wdata),
        .d_rvalid(d_rvalid), .d_rdata(d_rvalid ? d_data : 32'h0),
        .irq_external_pulse(irq_external_pulse), .mtip(mtip), .msip(msip), .meip(meip),
        .c_valid(c_valid), .c_pc(c_pc), .c_insn(c_insn), .c_rd(c_rd), .c_wdata(c_wdata),
        .t_valid(t_valid), .t_pc(t_pc), .t_cause(t_cause), .t_stop(), .core_wfi()
    );

    function [31:0] next_latency_state(input [31:0] state);
        next_latency_state = state * 32'd1664525 + 32'd1013904223;
    endfunction

    function integer sample_latency(input [31:0] state);
        sample_latency = dlat_min + state % (dlat_max - dlat_min + 1);
    endfunction

    initial begin : init
        integer i;
        if (!$value$plusargs("HEX=%s", firmware_hex)) firmware_hex = "firmware.hex";
        if (!$value$plusargs("TRACE=%s", trace_path)) trace_path = "dut_commit.trace";
        if (!$value$plusargs("TRAP_TRACE=%s", trap_trace_path)) trap_trace_path = "dut_trap.trace";
        if (!$value$plusargs("IRQ_TRACE=%s", irq_trace_path)) irq_trace_path = "dut_irq.trace";
        if (!$value$plusargs("MAX_CYCLES=%d", max_cycles)) max_cycles = 2000000;
        if (!$value$plusargs("STOP_ADDR=%h", stop_addr)) stop_addr = 32'hffffffff;
        if (!$value$plusargs("SEED=%d", seed)) seed = 1;
        if (!$value$plusargs("STALL_DENSITY=%d", stall_density)) stall_density = 12;
        if (!$value$plusargs("IRQ_DENSITY=%d", irq_density)) irq_density = 2;
        if (!$value$plusargs("IRQ_AT_CYCLE=%d", irq_at_cycle)) irq_at_cycle = -1;
        if (!$value$plusargs("DLAT_MIN=%d", dlat_min)) dlat_min = 0;
        if (!$value$plusargs("DLAT_MAX=%d", dlat_max)) dlat_max = 0;
        if (!$value$plusargs("DLAT_MODE=%d", dlat_mode)) dlat_mode = 0;
        if (!$value$plusargs("DEBUG_BRANCH=%d", debug_branch)) debug_branch = 0;
        if (!$value$plusargs("DEBUG_MUNIT=%d", debug_munit)) debug_munit = 0;
        if (!$value$plusargs("DEBUG_COMMIT_START=%d", debug_commit_start)) debug_commit_start = -1;
        if (!$value$plusargs("DEBUG_COMMIT_END=%d", debug_commit_end)) debug_commit_end = -1;
        if (dlat_min < 0 || dlat_max < dlat_min)
            $fatal(1, "invalid DLAT range: %0d..%0d", dlat_min, dlat_max);
        dlat_rng = seed;

        for (i = 0; i < MEM_WORDS; i = i + 1) memory[i] = 0;
        irq_scratch[0] = 0;
        irq_scratch[1] = 0;
        $readmemh(firmware_hex, memory);
        trace_fd = $fopen(trace_path, "w");
        trap_trace_fd = $fopen(trap_trace_path, "w");
        irq_trace_fd = $fopen(irq_trace_path, "w");
        if (!trace_fd || !trap_trace_fd || !irq_trace_fd) $fatal(1, "cannot open traces");
        $fdisplay(trace_fd, "idx,pc,instr,rd,wdata,csr");
        $fdisplay(trap_trace_fd, "idx,event,pc,instr,mepc,mcause,mtval,mstatus");
        $fdisplay(irq_trace_fd, "idx,event,pc,instr,mepc,mcause,mtval,mstatus,mip,mie");
        $display("M1A3_CORE ISSUE_WIDTH=%0d", dut.ISSUE_WIDTH);
    end

    // Bursts stall the memory interfaces for 1..6 cycles. Mode 0
    // adds a pre-grant wait. Mode 1 delays an accepted data response.
    // Drive stimuli on the falling edge and sample transfers on the rising edge.
    initial begin : stimulus
        integer random_seed, unused;
        @(negedge clk);
        random_seed = seed;
        unused = $urandom(random_seed);
        forever begin
            @(negedge clk);
            if (resetn) begin
                if (stall_left > 0) begin
                    stall_left = stall_left - 1;
                    mem_stall = 1;
                end else if (($urandom % 100) < stall_density) begin
                    stall_left = $urandom % 6;
                    mem_stall = 1;
                end else mem_stall = 0;

                if (pre_left > 0) begin
                    pre_left = pre_left - 1;
                    mem_stall = 1;
                end else if (d_req && !pre_sampled && dlat_max > 0 && dlat_mode == 0) begin
                    dlat_rng = next_latency_state(dlat_rng);
                    pre_left = sample_latency(dlat_rng);
                    pre_sampled = 1;
                    if (pre_left > 0) begin
                        pre_left = pre_left - 1;
                        mem_stall = 1;
                    end
                end

                irq_external_pulse = 0;
                if (watchdog == irq_at_cycle) msip = 1;
                if (($urandom % 1000) < irq_density) begin
                    case ($urandom % 4)
                        0: msip = 1;
                        1: mtip = 1;
                        2: meip = 1;
                        3: irq_external_pulse = 1;
                    endcase
                end
            end
        end
    end

    always @(posedge clk) if (resetn) begin : memory_ports
        integer byte_lane, latency;
        reg [31:0] next_state;
        if (mem_stall || post_left > 0) stall_cycles <= stall_cycles + 1;
        if (!d_req) pre_sampled <= 0;
        if (i_rvalid) i_pending <= 0;
        if (i_req && i_gnt) begin
            i_pending <= 1;
            i_data <= memory[word_index(i_addr)];
        end
        if (d_rvalid) d_pending <= 0;
        if (post_left > 0) post_left <= post_left - 1;
        if (d_accept) begin
            pre_sampled <= 0;
            d_pending <= 1;
            if (irq_mmio) begin
                d_data <= d_addr >= IRQ_ACK + 16 ? irq_scratch[d_addr[2]] : 32'h0;
                if (d_we && d_addr >= IRQ_ACK + 16)
                    for (byte_lane = 0; byte_lane < 4; byte_lane = byte_lane + 1)
                        if (d_be[byte_lane])
                            irq_scratch[d_addr[2]][8*byte_lane +: 8] <= d_wdata[8*byte_lane +: 8];
                if (d_we && d_addr == IRQ_ACK) begin
                    if (d_be[0] && d_wdata[3]) msip <= 0;
                    if (d_be[0] && d_wdata[7]) mtip <= 0;
                    if (d_be[1] && d_wdata[11]) meip <= 0;
                end
            end else begin
                d_data <= memory[word_index(d_addr)];
                if (d_we)
                    for (byte_lane = 0; byte_lane < 4; byte_lane = byte_lane + 1)
                        if (d_be[byte_lane])
                            memory[word_index(d_addr)][8*byte_lane +: 8] <= d_wdata[8*byte_lane +: 8];
                if (dlat_mode == 1 && dlat_max > 0) begin
                    next_state = next_latency_state(dlat_rng);
                    latency = sample_latency(next_state);
                    post_left <= latency;
                    post_cycles <= post_cycles + latency;
                    dlat_rng <= next_state;
                end
            end
        end
    end

    task log_event(
        input string kind,
        input [31:0] pc, insn, mepc, cause, mtval
    );
        integer idx;
        begin
            // X acts on the same edge as the older W retirement, if any.
            idx = commit_count + (c_valid ? 1 : 0);
            $fdisplay(trap_trace_fd, "%0d,%s,%08x,%08x,%08x,%08x,%08x,%08x",
                      idx, kind, pc, insn, mepc, cause, mtval, dut.u_csr.mstatus_val);
            $fdisplay(irq_trace_fd, "%0d,%s,%08x,%08x,%08x,%08x,%08x,%08x,%08x,%08x",
                      idx, kind, pc, insn, mepc, cause, mtval, dut.u_csr.mstatus_val,
                      dut.u_csr.mip_val, dut.u_csr.mie_val);
        end
    endtask

    always @(posedge clk) if (resetn) begin
        watchdog <= watchdog + 1;
        if (watchdog > max_cycles) begin
            $display("FAIL: watchdog timeout commits=%0d pc=%08x", commit_count, dut.x_pc);
            $display("IRQ_STATS stall_cycles=%0d post_wait_cycles=%0d", stall_cycles, post_cycles);
            $fatal(1);
        end

        if (debug_commit_start >= 0 && commit_count >= debug_commit_start && commit_count <= debug_commit_end)
            $display("IRQDBG cyc=%0d idx=%0d mem_stall=%0d x_pc=%08x w_pc=%08x retired=%0d trap_enter=%0d trap_exit=%0d",
                     watchdog, commit_count, mem_stall, dut.x_pc, c_pc, c_valid, t_valid, dut.x_adv && dut.id_is_mret);
        if (debug_branch != 0 && dut.x_valid && dut.id_is_branch)
            $display("BRDBG cyc=%0d pc=%08x instr=%08x taken=%0d pred=%08x next=%08x redirect=%0d",
                     watchdog, dut.x_pc, dut.x_instr, dut.br_taken, dut.pred_next, dut.act_next, dut.x_redirect);
        if (debug_munit != 0 && dut.x_valid && dut.id_is_md)
            $display("MDBUG cyc=%0d pc=%08x instr=%08x div_start=%0d div_done=%0d adv=%0d",
                     watchdog, dut.x_pc, dut.x_instr, dut.div_start, dut.div_done, dut.x_adv);

        if (c_valid) begin
            $fdisplay(trace_fd, "%0d,%08x,%08x,%0d,%08x,%03x", commit_count, c_pc, c_insn, c_rd, c_wdata,
                      (c_insn[6:0] == `OPC_SYSTEM && c_insn[14:12] != 0) ? c_insn[31:20] : 12'h000);
            commit_count <= commit_count + 1;
        end
        if (t_valid)
            log_event("enter", t_pc, dut.trap_insn, t_pc, t_cause, dut.trap_mtval);
        if (dut.x_adv && dut.id_is_mret)
            log_event("mret", dut.x_pc, dut.x_instr, dut.u_csr.mepc_o, 32'h0, dut.u_csr.mtval_val);

        if (d_accept && d_we && |d_be && d_addr == stop_addr && d_wdata != 0)
            tohost_seen <= 1;
        if (tohost_seen && c_valid) begin
            $display("IRQ_STATS stall_cycles=%0d post_wait_cycles=%0d", stall_cycles, post_cycles);
            $fclose(trace_fd);
            $fclose(trap_trace_fd);
            $fclose(irq_trace_fd);
            $display("PASS: riscv-dv DUT trace wrote %0d commits after tohost", commit_count + 1);
            $finish;
        end
    end
endmodule

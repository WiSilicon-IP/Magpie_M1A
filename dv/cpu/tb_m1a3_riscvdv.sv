// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// tb_m1a3_riscvdv.sv — core under the M1A riscv-dv Spike lockstep campaign
// -----------------------------------------------------------------------------
// Same contract as dv/cpu/regress/riscvdv/tb_riscvdv_lockstep.v (runner.py):
//   +HEX +TRACE +TRAP_TRACE +MAX_CYCLES +STOP_ADDR (tohost) +SEED +DLAT_MIN/+DLAT_MAX
//   commit trace  "idx,pc,instr,rd,wdata,csr"
//   trap trace    "idx,event,pc,instr,mepc,mcause,mtval,mstatus" (enter / mret)
// Memory: 256 KB at ELF_BASE 0x1000, both ports req / gnt / rvalid in order.
// DLAT_MIN..DLAT_MAX: extra data-response delay per access (+DLAT_MODE is accepted and ignored: the
// OBI port has no wrapper timing variants). +DGNT_DENY=P denies data requests with probability P/100.
// Trap rows use the core's X-stage trap signals (traps are taken in X); idx counts the commit made
// by W in the same cycle, so it equals the number of instructions retired before the trap.
// =============================================================================
`timescale 1ns / 1ns
`include "def.vh"
module tb_m1a3_riscvdv;
    reg clk = 1'b0, resetn = 1'b0;
    always #5 clk = ~clk;

    localparam MEM_WORDS = 65536;
    localparam [31:0] ELF_BASE = 32'h0000_1000;
    reg [31:0] memory [0:MEM_WORDS-1];
    function [15:0] widx(input [31:0] a);
        reg [31:0] o;
        begin o = (a >= ELF_BASE) ? (a - ELF_BASE) : a; widx = o[17:2]; end
    endfunction

    reg [4095:0] firmware_hex, trace_path, trap_trace_path;
    integer max_cycles, seed, dlat_min, dlat_max, dgnt_deny, i;
    reg [31:0] stop_addr, rng;
    function [31:0] rnd(input integer n);
        begin rng = rng * 32'd1664525 + 32'd1013904223; rnd = (n <= 0) ? 0 : (rng >> 8) % (n + 1); end
    endfunction

    wire        i_req, d_req, d_we, c_valid, t_valid, t_stop, core_wfi;
    wire [31:0] i_addr, d_addr, d_wdata, c_pc, c_insn, c_wdata, t_pc, t_cause;
    wire [ 3:0] d_be;
    wire [ 4:0] c_rd;
    reg         i_rvalid = 1'b0, d_rvalid = 1'b0, d_gnt_r = 1'b0;
    reg  [31:0] i_rdata = 32'h0, d_rdata = 32'h0;

    core #(.RESET_PC(ELF_BASE)) dut (
        .clk(clk), .resetn(resetn),
        .i_req(i_req), .i_addr(i_addr), .i_gnt(resetn), .i_rvalid(i_rvalid), .i_rdata(i_rdata),
        .d_req(d_req), .d_we(d_we), .d_be(d_be), .d_addr(d_addr), .d_wdata(d_wdata),
        .d_gnt(d_gnt_r), .d_rvalid(d_rvalid), .d_rdata(d_rdata),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .c_valid(c_valid), .c_pc(c_pc), .c_insn(c_insn), .c_rd(c_rd), .c_wdata(c_wdata),
        .t_valid(t_valid), .t_pc(t_pc), .t_cause(t_cause), .t_stop(t_stop), .core_wfi(core_wfi)
    );

    always @(negedge clk) d_gnt_r = resetn && ((dgnt_deny == 0) ? 1'b1 : (rnd(99) >= dgnt_deny));

    integer cyc = 0, k, last_i_t = 0, last_d_t = 0, dl;
    always @(posedge clk) cyc <= cyc + 1;
    reg [31:0] iq_data [0:15]; integer iq_t [0:15]; integer iq_h = 0, iq_n = 0;
    reg [31:0] dq_data [0:15]; integer dq_t [0:15]; integer dq_h = 0, dq_n = 0;
    always @(posedge clk) begin
        if (resetn && i_req) begin
            k = (iq_h + iq_n) % 16; iq_data[k] = memory[widx(i_addr)];
            last_i_t = (cyc > last_i_t) ? cyc : last_i_t + 1; iq_t[k] = last_i_t; iq_n = iq_n + 1;
        end
        if (resetn && d_req && d_gnt_r) begin
            k = (dq_h + dq_n) % 16; dq_data[k] = memory[widx(d_addr)];
            if (d_we) begin
                if (d_be[0]) memory[widx(d_addr)][ 7: 0] = d_wdata[ 7: 0];
                if (d_be[1]) memory[widx(d_addr)][15: 8] = d_wdata[15: 8];
                if (d_be[2]) memory[widx(d_addr)][23:16] = d_wdata[23:16];
                if (d_be[3]) memory[widx(d_addr)][31:24] = d_wdata[31:24];
            end
            dl = dlat_min + rnd(dlat_max - dlat_min);
            last_d_t = ((cyc + dl) > last_d_t) ? (cyc + dl) : last_d_t + 1; dq_t[k] = last_d_t; dq_n = dq_n + 1;
        end
        i_rvalid <= 1'b0; d_rvalid <= 1'b0;
        if (iq_n > 0 && iq_t[iq_h] <= cyc) begin
            i_rvalid <= 1'b1; i_rdata <= iq_data[iq_h]; iq_h = (iq_h + 1) % 16; iq_n = iq_n - 1;
        end
        if (dq_n > 0 && dq_t[dq_h] <= cyc) begin
            d_rvalid <= 1'b1; d_rdata <= dq_data[dq_h]; dq_h = (dq_h + 1) % 16; dq_n = dq_n - 1;
        end
    end

    integer trace_fd, trap_trace_fd, commit_count = 0;
    initial begin
        if (!$value$plusargs("HEX=%s", firmware_hex)) firmware_hex = "firmware.hex";
        if (!$value$plusargs("TRACE=%s", trace_path)) trace_path = "dut_commit.trace";
        if (!$value$plusargs("TRAP_TRACE=%s", trap_trace_path)) trap_trace_path = "dut_trap.trace";
        if (!$value$plusargs("MAX_CYCLES=%d", max_cycles)) max_cycles = 2000000;
        if (!$value$plusargs("STOP_ADDR=%h", stop_addr)) stop_addr = 32'hffff_ffff;
        if (!$value$plusargs("SEED=%d", seed)) seed = 1;
        if (!$value$plusargs("DLAT_MIN=%d", dlat_min)) dlat_min = 0;
        if (!$value$plusargs("DLAT_MAX=%d", dlat_max)) dlat_max = 0;
        if (!$value$plusargs("DGNT_DENY=%d", dgnt_deny)) dgnt_deny = 0;
        if (dlat_max < dlat_min) dlat_max = dlat_min;
        rng = seed;
        for (i = 0; i < MEM_WORDS; i = i + 1) memory[i] = 32'h0;
        $readmemh(firmware_hex, memory);
        trace_fd = $fopen(trace_path, "w");
        trap_trace_fd = $fopen(trap_trace_path, "w");
        if (trace_fd == 0 || trap_trace_fd == 0) begin $display("FAIL: could not open traces"); $fatal(1); end
        $fdisplay(trace_fd, "idx,pc,instr,rd,wdata,csr");
        $fdisplay(trap_trace_fd, "idx,event,pc,instr,mepc,mcause,mtval,mstatus");
        $display("M1A3_CORE ISSUE_WIDTH=%0d", dut.ISSUE_WIDTH);
    end

    always @(posedge clk) if (resetn) begin
        if (cyc > max_cycles) begin
            $display("FAIL: watchdog timeout commits=%0d pc=%08x", commit_count, dut.x_pc); $fatal(1);
        end
        if (c_valid) begin
            $fdisplay(trace_fd, "%0d,%08x,%08x,%0d,%08x,%03x", commit_count, c_pc, c_insn, c_rd, c_wdata,
                      ((c_insn[6:0] == `OPC_SYSTEM) && (c_insn[14:12] != 3'b000)) ? c_insn[31:20] : 12'h000);
            commit_count <= commit_count + 1;
        end
        if (t_valid)
            $fdisplay(trap_trace_fd, "%0d,enter,%08x,%08x,%08x,%08x,%08x,%08x",
                      commit_count + (c_valid ? 1 : 0), t_pc, dut.trap_insn, t_pc, t_cause,
                      dut.trap_mtval, dut.u_csr.mstatus_val);
        if (dut.x_adv && dut.id_is_mret)
            $fdisplay(trap_trace_fd, "%0d,mret,%08x,%08x,%08x,%08x,%08x,%08x",
                      commit_count + (c_valid ? 1 : 0), dut.x_pc, dut.x_instr, dut.u_csr.mepc_o, 32'h0,
                      dut.u_csr.mtval_val, dut.u_csr.mstatus_val);
        // tohost: the store is accepted on the data port
        if (d_req && d_gnt_r && d_we && d_addr == stop_addr && d_wdata != 32'h0) begin
            $display("[%0t ns] stop on tohost=%08x commits=%0d", $time, d_wdata, commit_count + (c_valid ? 1 : 0));
            $fclose(trace_fd); $fclose(trap_trace_fd);
            $display("PASS: riscv-dv DUT trace wrote %0d commits before tohost", commit_count + (c_valid ? 1 : 0));
            $finish;
        end
    end

    initial begin repeat (6) @(negedge clk); resetn = 1'b1; end
endmodule

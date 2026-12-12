// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns / 1ns
`include "def.vh"
// Interrupt x instruction-class x wait-state sweep testbench (one run = one point).
// Plusargs: +HEX= +EVT= +STOP_ADDR=%h +BLK_START=%h +BLK_END=%h +ILAT= +DLAT= +IRQ_SRC=(0 msip,1 mtip,2 meip) +IRQ_CYCLE=(-1 none)
// Event file lines (in commit order):
//   C,<cycle>,<pc>,<instr>,<rd>,<wdata>      retired instruction
//   E,<cycle>,<pc>,<mepc>,<mcause>           trap entry (sync or interrupt)
//   W,<cycle>,<addr>,<wdata>,<wstrb>         data-bus write outside the TB scratch page
//   B,<start_cycle>,<end_cycle>              first retirement of BLK_START / BLK_END
// Scratch page 0xFFFFF000-0xFFFFFFFF (reachable as imm(x0)): handler save area; a store to 0xFFFFFFE0 clears the IRQ lines.
module tb_irq_sweep;
    reg clk = 1'b0, resetn = 1'b0;
    always #5 clk = ~clk;
    localparam ELF_BASE = 32'h00001000;
    localparam [31:0] IRQ_ACK = 32'hFFFF_FFE0;

    wire trap; wire [31:0] i_mem_addr; wire i_mem_en; reg [31:0] i_mem_rdata;
    wire d_mem_valid; wire [31:0] d_mem_addr, d_mem_wdata; wire [3:0] d_mem_wstrb; reg [31:0] d_mem_rdata;
    wire [31:0] dbg_pc, dbg_instr; wire [2:0] dbg_state; wire h_o, m_o, e_o; wire [31:0] a_o;
    reg mem_stall = 1'b0, msip = 1'b0, mtip = 1'b0, meip = 1'b0;

    core #(.RESET_PC(ELF_BASE), .RV32A(1)) dut (
        .clk(clk), .resetn(resetn), .trap(trap), .mem_stall(mem_stall),
        .i_mem_addr(i_mem_addr), .i_mem_en(i_mem_en), .i_mem_rdata(i_mem_rdata),
        .d_mem_valid(d_mem_valid), .d_mem_addr(d_mem_addr), .d_mem_wdata(d_mem_wdata),
        .d_mem_wstrb(d_mem_wstrb), .d_mem_rdata(d_mem_rdata),
        .irq_external_pulse(1'b0), .mtip(mtip), .msip(msip), .meip(meip),
        .dm_halt_req(1'b0), .dm_resume_req(1'b0), .dm_hart_halted(h_o), .debug_mode_o(m_o),
        .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'h0), .dm_acc_wdata(32'h0),
        .dm_acc_rdata(a_o), .dm_acc_err(e_o),
        .dbg_pc(dbg_pc), .dbg_instr(dbg_instr), .dbg_state(dbg_state));

    reg [31:0] memory [0:16383];          // 64 KiB at ELF_BASE
    reg [31:0] scratch [0:1023];          // 4 KiB page at 0xFFFFF000
    wire [31:0] i_off = i_mem_addr - ELF_BASE;
    wire [31:0] d_off = d_mem_addr - ELF_BASE;
    wire d_scr = (d_mem_addr[31:12] == 20'hFFFFF);

    reg [4095:0] hex, evt; integer fd; reg [31:0] stop_addr, blk_start, blk_end;
    integer ilat, dlat, slow_lat, access_lat, irq_src, irq_cycle, cycle, start_cyc, end_cyc;
    reg [31:0] slow_start, slow_end;

    always @(posedge clk) begin
        if (i_mem_en) i_mem_rdata <= memory[i_off[15:2]];
        if (d_mem_valid && !mem_stall) begin
            if (d_scr) begin
                d_mem_rdata <= scratch[d_mem_addr[11:2]];
                if (|d_mem_wstrb) scratch[d_mem_addr[11:2]] <= d_mem_wdata;   // handler uses full-word accesses only
            end else begin
                d_mem_rdata <= memory[d_off[15:2]];
                if (d_mem_wstrb[0]) memory[d_off[15:2]][ 7: 0] <= d_mem_wdata[ 7: 0];
                if (d_mem_wstrb[1]) memory[d_off[15:2]][15: 8] <= d_mem_wdata[15: 8];
                if (d_mem_wstrb[2]) memory[d_off[15:2]][23:16] <= d_mem_wdata[23:16];
                if (d_mem_wstrb[3]) memory[d_off[15:2]][31:24] <= d_mem_wdata[31:24];
            end
        end
    end

    // Wait-state model: each new fetch address / new data access is held for ILAT / DLAT stall cycles
    // (the core's mem_stall freezes the pipeline; any stall pattern is legal for the core).
    integer stall_left = 0; reg [31:0] last_i = 32'hffff_ffff; reg d_pending = 1'b0;
    always @(negedge clk) if (resetn) begin
        if (stall_left > 0) begin
            stall_left = stall_left - 1; mem_stall = 1'b1;
        end else begin
            mem_stall = 1'b0;
            access_lat = (d_mem_addr >= slow_start && d_mem_addr < slow_end) ? slow_lat : dlat;
            if (d_mem_valid && !d_pending && access_lat > 0) begin
                d_pending = 1'b1; stall_left = access_lat - 1; mem_stall = 1'b1;
            end else if (i_mem_en && i_mem_addr != last_i && ilat > 0) begin
                last_i = i_mem_addr; stall_left = ilat - 1; mem_stall = 1'b1;
            end
        end
    end
    always @(posedge clk) if (resetn && !mem_stall) d_pending <= 1'b0;

    // Interrupt source: level, raised at IRQ_CYCLE, cleared by the handler's store to IRQ_ACK.
    always @(negedge clk) if (resetn && cycle == irq_cycle) begin
        $fdisplay(fd, "A,%0d", cycle);
        case (irq_src) 0: msip = 1'b1; 1: mtip = 1'b1; default: meip = 1'b1; endcase
    end
    always @(posedge clk) if (resetn && d_mem_valid && !mem_stall && |d_mem_wstrb && d_mem_addr == IRQ_ACK) begin
        msip <= 1'b0; mtip <= 1'b0; meip <= 1'b0;
    end

    always @(posedge clk) if (resetn) begin
        cycle <= cycle + 1;
        if (cycle > 200000) begin $display("FAIL: watchdog pc=%08x", dbg_pc); $fclose(fd); $finish; end
        if (d_mem_valid && |d_mem_wstrb && d_mem_addr == stop_addr && d_mem_wdata != 0) begin
            $fdisplay(fd, "B,%0d,%0d", start_cyc, end_cyc);
            $display("DONE cycle=%0d", cycle); $fclose(fd); $finish;
        end
        if (d_mem_valid && !mem_stall && |d_mem_wstrb && !d_scr)
            $fdisplay(fd, "W,%0d,%08x,%08x,%1x", cycle, d_mem_addr, d_mem_wdata, d_mem_wstrb);
        if (dut.wb_instr_retired && !dut.ex_wb_illegal_r) begin
            $fdisplay(fd, "C,%0d,%08x,%08x,%0d,%08x", cycle, dut.ex_wb_pc_r, dut.ex_wb_instr_r,
                      (dut.rfu_we && dut.rfu_wr_idx != 0) ? dut.rfu_wr_idx : 5'd0,
                      (dut.rfu_we && dut.rfu_wr_idx != 0) ? dut.rfu_wr_data : 32'h0);
            if (dut.ex_wb_pc_r == blk_start && start_cyc < 0) start_cyc = cycle;
            if (dut.ex_wb_pc_r == blk_end && end_cyc < 0) end_cyc = cycle;
        end
        if (dut.wb_trap_enter)
            $fdisplay(fd, "E,%0d,%08x,%08x,%08x", cycle, dut.ex_wb_pc_r, dut.wb_trap_pc_for_mepc, dut.wb_trap_cause);
    end

    integer k;
    initial begin
        for (k = 0; k < 16384; k = k + 1) memory[k] = 32'h0;
        for (k = 0; k < 1024; k = k + 1) scratch[k] = 32'h0;
        if (!$value$plusargs("HEX=%s", hex)) hex = "firmware.hex";
        if (!$value$plusargs("EVT=%s", evt)) evt = "events.csv";
        if (!$value$plusargs("STOP_ADDR=%h", stop_addr)) stop_addr = 32'hffff_ffff;
        if (!$value$plusargs("BLK_START=%h", blk_start)) blk_start = 32'hffff_ffff;
        if (!$value$plusargs("BLK_END=%h", blk_end)) blk_end = 32'hffff_ffff;
        if (!$value$plusargs("ILAT=%d", ilat)) ilat = 0;
        if (!$value$plusargs("DLAT=%d", dlat)) dlat = 0;
        if (!$value$plusargs("SLOW_LAT=%d", slow_lat)) slow_lat = 0;
        if (!$value$plusargs("SLOW_START=%h", slow_start)) slow_start = 0;
        if (!$value$plusargs("SLOW_END=%h", slow_end)) slow_end = 0;
        if (!$value$plusargs("IRQ_SRC=%d", irq_src)) irq_src = 0;
        if (!$value$plusargs("IRQ_CYCLE=%d", irq_cycle)) irq_cycle = -1;
        $readmemh(hex, memory);
        fd = $fopen(evt, "w");
        cycle = 0; start_cyc = -1; end_cyc = -1;
        repeat (6) @(posedge clk);
        resetn = 1'b1;
    end
endmodule

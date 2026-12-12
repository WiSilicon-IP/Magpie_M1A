// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
`timescale 1ns/1ps
`ifndef LEGACY_RESET_PC
`define LEGACY_RESET_PC 0
`endif
module tb_legacy #(parameter PMP_ENTRIES = 0);
    localparam logic [31:0] RESET_PC = `LEGACY_RESET_PC;
    reg clk = 0, resetn = 0;
    always #5 clk = ~clk;

    wire i_req, d_req, d_we, c_valid, t_valid;
    wire [31:0] i_addr, d_addr, d_wdata, c_pc, c_insn, c_wdata, t_pc, t_cause;
    wire [4:0] c_rd;
    wire [3:0] d_be;
    reg i_rvalid = 0, d_rvalid = 0;
    reg [31:0] i_rdata = 0, d_rdata = 0;

    core #(.RESET_PC(RESET_PC), .PMP_ENTRIES(PMP_ENTRIES)) dut (
        .clk(clk), .resetn(resetn),
        .i_req(i_req), .i_addr(i_addr), .i_gnt(resetn),
        .i_rvalid(i_rvalid), .i_rdata(i_rdata), .i_err(1'b0),
        .d_req(d_req), .d_addr(d_addr), .d_gnt(resetn),
        .d_we(d_we), .d_be(d_be), .d_wdata(d_wdata),
        .d_rvalid(d_rvalid), .d_rdata(d_rdata), .d_err(1'b0),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .c_valid(c_valid), .c_pc(c_pc), .c_insn(c_insn), .c_rd(c_rd), .c_wdata(c_wdata),
        .t_valid(t_valid), .t_pc(t_pc), .t_cause(t_cause), .t_stop(), .core_wfi()
    );

    // Shared RAM. Legacy images generally alias high addresses to low RAM.
    reg [31:0] memory [0:1048575];
    int unsigned mask = 20'hfffff;
    bit signature_mode, mepc_mode, mimpid_mode, bpras_mode, pmp_trace;
    int trace_fd, event_fd;
    int commits = 0, cycles = 0, max_cycles = 200000, min_commits = 8;

    initial begin
        if ($value$plusargs("word_mask=%h", mask)) begin
            if (mask >= $size(memory)) $fatal(1, "invalid RAM mask");
        end
        void'($value$plusargs("max_cycles=%d", max_cycles));
        void'($value$plusargs("min_commits=%d", min_commits));
        signature_mode = $test$plusargs("signature");
        bpras_mode = $test$plusargs("bpras");
        mepc_mode = $test$plusargs("mepc");
        mimpid_mode = $test$plusargs("mimpid");
        pmp_trace = $test$plusargs("pmp_trace");
        $readmemh("firmware.hex", memory);
        trace_fd = $fopen("dut_commit.trace", "w");
        event_fd = $fopen("events.trace", "w");
        if (!trace_fd || !event_fd) $fatal(1, "trace open failed");
        $fdisplay(trace_fd, "idx,pc,instr,rd,wdata");
        repeat (6) @(negedge clk);
        resetn = 1;
    end

    task automatic finish_case;
        $fclose(trace_fd);
        $fclose(event_fd);
        $display("PASS: m1a3 legacy simulation, %0d commits", commits);
        $finish;
    endtask

    always @(posedge clk) if (resetn) begin
        cycles = cycles + 1;
        i_rvalid <= i_req;
        d_rvalid <= d_req;
        if (i_req) i_rdata <= memory[(i_addr >> 2) & mask];
        if (pmp_trace) begin
            if (d_req) $fdisplay(event_fd, "DATA %0d %08x %08x", cycles, dut.x_pc, d_addr);
            if (dut.fd_ras_ret)
                $fdisplay(event_fd, "RAS %0d %08x %08x", cycles, dut.fd_pc, dut.ras_top);
            if (dut.x_csr_wr_now && dut.x_pmp_wr &&
                (!dut.x_redirect || dut.x_redirect_pc !== dut.x_pc_next))
                $fatal(1, "PMP CSR write did not refetch next instruction");
        end
        if (d_req) begin
            d_rdata <= memory[(d_addr >> 2) & mask];
            if (d_we) begin
                $fdisplay(event_fd, "STORE %0d %08x %08x %x", cycles, d_addr, d_wdata, d_be);
                if (!((mepc_mode || bpras_mode) && d_addr[28]))
                    for (int b = 0; b < 4; b++)
                        if (d_be[b]) memory[(d_addr >> 2) & mask][8*b +: 8] <= d_wdata[8*b +: 8];
            end
        end

        // W can retire in the same cycle as the younger X instruction traps.
        if (c_valid) begin
            $fdisplay(trace_fd, "%0d,%08x,%08x,%0d,%08x", commits, c_pc, c_insn, c_rd, c_wdata);
            commits = commits + 1;
            if (mimpid_mode && c_pc == 32'h100) begin
                if (c_rd !== 5'd3 || c_wdata !== 32'h00020000)   // M1A v2.0 mimpid
                    $fatal(1, "MIMPID rd=%0d value=%08x", c_rd, c_wdata);
                finish_case();
            end
        end
        if (t_valid) begin
            $fdisplay(event_fd, "TRAP %0d %08x %08x", cycles, t_pc, t_cause);
            if (pmp_trace)
                $fdisplay(event_fd, "MTVAL %0d %08x", cycles, dut.trap_mtval);
            if (bpras_mode) $fatal(1, "unexpected BP/RAS trap pc=%08x cause=%08x", t_pc, t_cause);
            if (!signature_mode && !mepc_mode && !mimpid_mode && t_cause == 3) begin
                if (commits < min_commits) $fatal(1, "early EBREAK pc=%08x commits=%0d", t_pc, commits);
                finish_case();
            end
        end
        if (signature_mode && d_req && d_we && d_addr == 32'h3f0) begin
            if (d_be !== 4'hf || d_wdata !== 32'd1)
                $fatal(1, "bad firmware signature %08x be=%x", d_wdata, d_be);
            finish_case();
        end
        if (mepc_mode && d_req && d_we && d_addr == 32'h10000100) finish_case();
        if (bpras_mode && cycles == max_cycles) finish_case();
        if (cycles >= max_cycles)
            $fatal(1, "watchdog cycles=%0d commits=%0d fetch=%08x", cycles, commits, i_addr);
    end
endmodule

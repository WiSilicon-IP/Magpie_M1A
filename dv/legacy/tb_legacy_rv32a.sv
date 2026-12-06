// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
`timescale 1ns/1ps
module tb_legacy_rv32a #(parameter PMP_ENTRIES = 0, BUS_ERR_EN = 0, RESET_PC = 0);
    reg clk = 0, resetn = 0;
    always #5 clk = ~clk;

    wire i_req, d_req, d_we, c_valid, t_valid;
    wire [31:0] i_addr, d_addr, d_wdata, c_pc, c_insn, c_wdata, t_pc, t_cause;
    wire [4:0] c_rd;
    wire [3:0] d_be;
    reg i_rvalid = 0;
    reg [31:0] i_rdata = 0, response = 0;
    reg response_error = 0, irq_pulse = 0;
    int cycle = 0, remaining = 0, delay_cycles = 0, denied = 0, amo_denied = 0;
    int fd, events, commits = 0;
    int unsigned irq_pc = -1, stop_pc = -1;
    bit irq_sent = 0, grant_held = 0, stall, bus_errors;
    reg [31:0] memory [0:4095];
    wire force_stall = stall && !grant_held;
    wire d_gnt = resetn && remaining <= 1 && !force_stall;
    wire d_rvalid = remaining == 1;
    wire d_error = bus_errors && (d_addr[31:4] == 'h30 || (d_addr[31:4] == 'h31 && d_we));

    core #(.RESET_PC(RESET_PC), .RV32A(1), .PMP_ENTRIES(PMP_ENTRIES), .BUS_ERR_EN(BUS_ERR_EN)) dut (
        .clk(clk), .resetn(resetn),
        .i_req(i_req), .i_addr(i_addr), .i_gnt(resetn),
        .i_rvalid(i_rvalid), .i_rdata(i_rdata), .i_err(1'b0),
        .d_req(d_req), .d_addr(d_addr), .d_gnt(d_gnt),
        .d_we(d_we), .d_be(d_be), .d_wdata(d_wdata),
        .d_rvalid(d_rvalid), .d_rdata(response), .d_err(response_error),
        .irq_external_pulse(irq_pulse), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .c_valid(c_valid), .c_pc(c_pc), .c_insn(c_insn), .c_rd(c_rd), .c_wdata(c_wdata),
        .t_valid(t_valid), .t_pc(t_pc), .t_cause(t_cause), .t_stop(), .core_wfi()
    );

    initial begin
        stall = $test$plusargs("stall");
        bus_errors = $test$plusargs("bus_errors");
        void'($value$plusargs("irq_pc=%h", irq_pc));
        void'($value$plusargs("stop_pc=%h", stop_pc));
        void'($value$plusargs("delay=%d", delay_cycles));
        foreach (memory[i]) memory[i] = bus_errors ? 32'h13 : 0;
        $readmemh("firmware.hex", memory);
        fd = $fopen("dut_commit.trace", "w");
        events = $fopen("events.trace", "w");
        if (!fd || !events) $fatal(1, "trace open failed");
        $fdisplay(fd, "idx,pc,instr,rd,wdata");
        repeat (6) @(negedge clk);
        resetn = 1;
    end

    task automatic finish_case;
        if (irq_pc != -1 && !irq_sent) $fatal(1, "AMO IRQ injection did not occur");
        if (stall && (denied < 2 || !amo_denied)) $fatal(1, "missing OBI grant denials");
        $display("PASS: legacy RV32A denied=%0d amo_denied=%0d", denied, amo_denied);
        $fclose(fd);
        $fclose(events);
        $finish;
    endtask

    always @(posedge clk) if (resetn) begin
        cycle <= cycle + 1;
        i_rvalid <= i_req;
        if (i_req) i_rdata <= memory[i_addr[13:2]];
        irq_pulse <= 0;
        // Inject while the AMO read beat is in flight. The core must finish
        // the AMO before servicing the pending IRQ at the next boundary.
        if (!irq_sent && dut.amo_rd_req && d_gnt && dut.x_pc == irq_pc) begin
            irq_pulse <= 1;
            irq_sent <= 1;
            $fdisplay(events, "IRQ %08h", dut.x_pc);
        end
        if (remaining > 0) remaining <= remaining - 1;
        if (d_req && remaining <= 1) grant_held <= force_stall;
        if (d_req && force_stall && remaining <= 1) begin
            denied++;
            if (dut.x_amo) amo_denied++;
        end
        if (d_req && d_gnt) begin
            remaining <= delay_cycles + 1;
            response <= d_error ? 32'hbad0bad0 : memory[d_addr[13:2]];
            response_error <= d_error;
            $fdisplay(events, "DATA %08h %08h %b %b", dut.x_pc, d_addr, d_we, d_error);
            if (d_we && !d_error) begin
                for (int lane = 0; lane < 4; lane++)
                    if (d_be[lane]) memory[d_addr[13:2]][8*lane +: 8] <= d_wdata[8*lane +: 8];
            end
        end
        if (t_valid)
            $fdisplay(events, "TRAP %08h %08h %08h %b", t_pc, t_cause, dut.trap_mtval, dut.w_berr);
        if (c_valid) begin
            $fdisplay(fd, "%0d,%08h,%08h,%0d,%08h", commits, c_pc, c_insn, c_rd, c_wdata);
            commits++;
            if (c_pc == stop_pc) finish_case();
        end
        if (d_req && d_gnt && d_we && d_addr == 'h3f0 && stop_pc == -1) begin
            if (d_be !== 4'hf || d_wdata !== 32'd1) $fatal(1, "firmware signature=%h", d_wdata);
            finish_case();
        end
        if (cycle >= 20000) $fatal(1, "watchdog pc=%h", dut.x_pc);
    end
endmodule

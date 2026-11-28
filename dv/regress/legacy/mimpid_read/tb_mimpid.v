// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
`timescale 1ns/1ps
module tb_mimpid;
    reg clk = 0;
    always #5 clk = ~clk;
    reg resetn = 0;
    reg we = 0;
    wire [31:0] normal_read, debug_read, override_read;
    csr u_default (
        .clk(clk), .resetn(resetn), .csr_raddr(12'hf13), .csr_rdata(normal_read),
        .csr_we(we), .csr_waddr(12'hf13), .csr_op(2'b01),
        .csr_wdata(32'hffffffff), .csr_old_val(32'h0), .instr_retired(1'b0),
        .trap_enter(1'b0), .trap_exit(1'b0), .debug_csr_we(we),
        .debug_csr_waddr(12'hf13), .debug_csr_wdata(32'hffffffff),
        .debug_csr_rdata(debug_read), .debug_halt_enter(1'b0),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0)
    );
    csr #(.MIMPID(32'h12345678)) u_override (
        .clk(clk), .resetn(resetn), .csr_raddr(12'hf13), .csr_rdata(override_read),
        .csr_we(1'b0), .instr_retired(1'b0), .trap_enter(1'b0), .trap_exit(1'b0),
        .debug_csr_we(1'b0), .debug_halt_enter(1'b0), .irq_external_pulse(1'b0),
        .mtip(1'b0), .msip(1'b0), .meip(1'b0)
    );
    initial begin
        #12 resetn = 1;
        #1;
        if (normal_read !== 32'h00010300 || debug_read !== 32'h00010300 ||
            override_read !== 32'h12345678) $fatal(1, "mimpid read mismatch");
        we = 1;
        #10 we = 0;
        #1;
        if (normal_read !== 32'h00010300 || debug_read !== 32'h00010300)
            $fatal(1, "mimpid changed after write");
        $display("LEGACY_TEST PASS mimpid_read");
        $finish;
    end
endmodule

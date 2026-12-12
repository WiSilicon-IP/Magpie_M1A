// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
`timescale 1ns/1ps
module tb_pmp_granularity;
    reg clk=0, resetn=0, we=0;
    reg [11:0] addr=0;
    reg [31:0] data=0;
    wire [31:0] rd;
    wire [255:0] pa;
    always #5 clk=~clk;
    csr #(.PMP_ENTRIES(4), .PMP_GRANULARITY(2)) dut (
        .clk(clk), .resetn(resetn), .csr_raddr(addr), .csr_rdata(rd),
        .csr_we(we), .csr_waddr(addr), .csr_op(2'b01), .csr_wdata(data),
        .csr_old_val(32'b0), .instr_retired(1'b0), .trap_enter(1'b0),
        .trap_exit(1'b0), .debug_csr_we(1'b0), .debug_halt_enter(1'b0),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .pmp_addr_o(pa)
    );
    task write_csr(input [11:0] a, input [31:0] d);
        begin @(negedge clk); addr=a; data=d; we=1; @(negedge clk); we=0; #1; end
    endtask
    task check(input [11:0] a, input [31:0] expected);
        begin addr=a; #1; if (rd !== expected) $fatal(1,"csr %h: %h expected %h",a,rd,expected); end
    endtask
    initial begin
        #12 resetn=1;
        write_csr(12'h3b0, 32'h1234567b);
        check(12'h3b0, 32'h12345678);
        write_csr(12'h3a0, 32'h10); // NA4 becomes OFF
        check(12'h3a0, 32'h0);
        write_csr(12'h3a0, 32'h18); // NAPOT forces bit G-2 to one
        check(12'h3b0, 32'h1234567b);
        if (pa[31:0] !== 32'h1234567b) $fatal(1,"matching address");
        write_csr(12'h3b0, 32'h12345678);
        check(12'h3b0, 32'h12345679);
        write_csr(12'h3a0, 32'h08); // TOR clears G low bits
        check(12'h3b0, 32'h12345678);
        write_csr(12'h3a0, 32'h18);
        check(12'h3b0, 32'h12345679);
        $display("LEGACY_TEST PASS pmp_granularity"); $finish;
    end
endmodule

// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// tb_m1a3_nmi.sv — NMI (NMI_EN = 1) and mimpid of core with interrupts disabled (MIE = 0):
//   1 an NMI pulse enters the handler (mcause = NMI_CAUSE, mepc = an instruction of the loop)
//   2 an NMI pulsed while the handler runs is held until mret, then taken (mepc = the return address)
//   3 the program sleeps in WFI with MIE = 0; an NMI wakes it and is taken
//   mimpid reads 0x0002_0000; the program ends with ebreak after three NMIs.
// +define+NMI_GATED: the core runs on a clock gated by core_wfi through soc_icg (SoC WFI_CG_EN = 1),
// the NMI comes from the free-running clock domain: the WFI wake must still happen (the pulse used to
// be lost because the NMI edge latch is in the gated domain; found by the coverage closure).
`timescale 1ns / 1ns
module tb_m1a3_nmi;
    reg clk = 1'b0, resetn = 1'b0;
    always #5 clk = ~clk;
    reg [31:0] mem [0:16383];
    integer cyc = 0, errors = 0, nmis = 0, i;
    wire cpu_clk;
    always @(posedge cpu_clk) cyc <= cyc + 1;
    wire        i_req, d_req, d_we, c_valid, t_valid, t_stop, core_wfi;
    wire [31:0] i_addr, d_addr, d_wdata, c_pc, c_insn, c_wdata, t_pc, t_cause;
    wire [ 4:0] c_rd;
    wire [ 3:0] d_be;
    reg         i_rvalid = 1'b0, d_rvalid = 1'b0, nmi = 1'b0;
    reg  [31:0] i_rdata = 32'h0, d_rdata = 32'h0;
`ifdef NMI_GATED
    soc_icg u_cpu_icg (.clk_i(clk), .en_i(!core_wfi), .clk_o(cpu_clk));
`else
    assign cpu_clk = clk;
`endif
    core #(.RESET_PC(32'h0), .NMI_EN(1)) dut (
        .clk(cpu_clk), .resetn(resetn),
        .i_req(i_req), .i_addr(i_addr), .i_gnt(resetn), .i_rvalid(i_rvalid), .i_rdata(i_rdata), .i_err(1'b0),
        .d_req(d_req), .d_we(d_we), .d_be(d_be), .d_addr(d_addr), .d_wdata(d_wdata),
        .d_gnt(resetn), .d_rvalid(d_rvalid), .d_rdata(d_rdata), .d_err(1'b0),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .c_valid(c_valid), .c_pc(c_pc), .c_insn(c_insn), .c_rd(c_rd), .c_wdata(c_wdata),
        .t_valid(t_valid), .t_pc(t_pc), .t_cause(t_cause), .t_stop(t_stop), .core_wfi(core_wfi),
        .dm_halt_req(1'b0), .dm_resume_req(1'b0), .dm_hart_halted(), .dm_acc_en(1'b0), .dm_acc_write(1'b0),
        .dm_acc_regno(16'h0), .dm_acc_wdata(32'h0), .dm_acc_rdata(), .dm_acc_err(),
        .nmi_i(nmi), .reset_pc(32'hdead_beef), .dbg_state());
    always @(posedge cpu_clk) begin
        i_rvalid <= resetn && i_req; i_rdata <= mem[i_addr[15:2]];
        d_rvalid <= resetn && d_req; d_rdata <= mem[d_addr[15:2]];
        if (resetn && d_req && d_we) mem[d_addr[15:2]] <= d_wdata;
    end
    reg [31:0] a_handler, a_wfi_phase, a_loop_lo, a_loop_hi;
    reg in_handler = 1'b0, slept = 1'b0, mimpid_seen = 1'b0;
    always @(posedge cpu_clk) if (resetn) begin
        if (c_valid && c_insn == 32'hf1302473) begin   // csrr s0, mimpid
            mimpid_seen <= 1'b1;
            if (c_wdata !== 32'h0002_0000) begin errors++; $display("FAIL mimpid %08x", c_wdata); end
        end
        if (t_valid && !t_stop) begin
            nmis = nmis + 1;
            $display("NMI %0d at cycle %0d: cause %08x mepc %08x", nmis, cyc, t_cause, t_pc);
            if (t_cause !== 32'h8000_0010) begin errors++; $display("FAIL cause"); end
            if (in_handler) begin errors++; $display("FAIL NMI taken inside the handler (before mret)"); end
            if (nmis == 3 && t_pc !== a_wfi_phase + 4) begin errors++; $display("FAIL 3rd NMI mepc %08x (after WFI %08x)", t_pc, a_wfi_phase + 4); end
            in_handler <= 1'b1;
        end
        if (c_valid && c_insn == 32'h30200073) in_handler <= 1'b0;   // mret
        if (t_valid && t_stop) begin
            if (nmis != 3) begin errors++; $display("FAIL %0d NMIs taken (3 expected)", nmis); end
            if (!slept) begin errors++; $display("FAIL core never slept in WFI"); end
            if (!mimpid_seen) begin errors++; $display("FAIL mimpid not read"); end
            $display("%s nmi test errors=%0d", errors == 0 ? "PASS" : "FAIL", errors);
            $finish;
        end
    end
    always @(posedge clk) if (core_wfi) slept <= 1'b1;   // free-running clock: the gated one stops
    task pulse; @(negedge clk); nmi = 1'b1; @(negedge clk); nmi = 1'b0; endtask
    initial begin
        void'($value$plusargs("HANDLER=%h", a_handler));
        void'($value$plusargs("WFI=%h", a_wfi_phase));
        for (i = 0; i < 16384; i = i + 1) mem[i] = 32'h0;
        $readmemh("prog.hex", mem);
        repeat (4) @(negedge clk); resetn = 1'b1;
        repeat (100) @(negedge clk); pulse;                      // 1: while looping
        wait (in_handler); repeat (5) @(negedge clk); pulse;     // 2: inside the handler: held until mret
        wait (!in_handler); wait (in_handler); wait (!in_handler);
        wait (core_wfi); repeat (20) @(negedge clk); pulse;      // 3: wakes WFI (MIE = 0)
    end
    initial begin #200000; $display("FAIL: timeout (nmis=%0d)", nmis); $finish; end
endmodule

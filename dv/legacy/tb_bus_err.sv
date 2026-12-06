// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// OBI port of the v1.x directed bus error bench.
module tb_bus_err #(parameter EN = 1);
    reg clk = 0, resetn = 0;
    always #5 clk = ~clk;
    reg [31:0] mem [0:255];
    integer IWAIT = 0, DWAIT = 0, i;
    wire ireq, dreq, dwe, committed, trapped;
    wire [31:0] iaddr, daddr, dwdata, commit_pc, trap_pc, cause;
    wire [3:0] dstrb;
    reg [3:0] iv = 0, dv = 0, ie = 0, de = 0;
    reg [31:0] ir [0:3], dr [0:3];
    wire ierr = iaddr == 'h200 || iaddr == 'h284;
    wire derr = daddr[31:4] == 'h30;
    integer bad_writes = 0, commits = 0, traps = 0;
    integer trace_fd;
    bit saw_younger_store = 0;
    reg [31:0] a1, a2, a3, a4, a_done;

    always @(posedge clk) if (resetn) begin
        iv <= {iv[2:0], ireq};
        dv <= {dv[2:0], dreq};
        ie <= {ie[2:0], ierr};
        de <= {de[2:0], derr};
        ir[0] <= ierr && EN ? 32'hdead_dead : mem[iaddr[9:2]];
        dr[0] <= derr && EN ? 32'hbad0_bad0 : mem[daddr[9:2]];
        for (int j = 1; j <= 3; j++) begin
            ir[j] <= ir[j-1];
            dr[j] <= dr[j-1];
        end
        if (EN && dut.w_valid && dut.w_pc == a2 && dut.x_valid &&
            dut.x_is_mem && dwe && daddr == 'h108)
            saw_younger_store = 1;
        if (dreq && dwe) begin
            if (EN && daddr == 'h108) $fatal(1, "younger store reached OBI");
            if (derr) bad_writes++;
            else for (int b = 0; b < 4; b++)
                if (dstrb[b]) mem[daddr[9:2]][8*b +: 8] <= dwdata[8*b +: 8];
        end
        if (EN && dut.w_valid && dut.w_mem && !(dv[DWAIT] && !de[DWAIT]) && dreq)
            $fatal(1, "younger request while W can report a bus error");
        if (committed) begin
            commits++;
            if (EN && (commit_pc == a1 || commit_pc == a2 || commit_pc == a3 ||
                       commit_pc == a4 || commit_pc == 'h200 || commit_pc == 'h282))
                $fatal(1, "faulting PC committed: %h", commit_pc);
        end
        if (trapped) begin
            $fdisplay(trace_fd, "TRAP pc=%08h cause=%08h mtval=%08h W=%b",
                      trap_pc, cause, dut.trap_mtval, dut.w_berr);
            case (traps)
                0: check_trap(a1, 5, 'h300, 1);
                1: check_trap(a2, 7, 'h304, 1);
                2: check_trap('h200, 1, 'h200, 0);
                3: check_trap(a3, 5, 'h309, 1);
                4: check_trap(a4, 7, 'h30c, 1);
                5: check_trap('h282, 1, 'h284, 0);
                default: $fatal(1, "unexpected extra trap");
            endcase
            traps++;
        end
    end

    task check_trap(input [31:0] pc, expected_cause, mtval, input bit from_w);
        if (!EN || {trap_pc, cause, dut.trap_mtval, dut.w_berr} !==
                   {pc, expected_cause, mtval, from_w})
            $fatal(1, "trap PC/cause/mtval/W = %h/%h/%h/%b expected %h/%h/%h/%b",
                   trap_pc, cause, dut.trap_mtval, dut.w_berr, pc, expected_cause, mtval, from_w);
    endtask

    core #(.BUS_ERR_EN(EN)) dut (
        .clk(clk), .resetn(resetn),
        .i_req(ireq), .i_addr(iaddr), .i_gnt(resetn),
        .i_rdata(ir[IWAIT]), .i_rvalid(iv[IWAIT]), .i_err(ie[IWAIT]),
        .d_req(dreq), .d_addr(daddr), .d_we(dwe), .d_be(dstrb), .d_wdata(dwdata),
        .d_gnt(dreq && resetn), .d_rdata(dr[DWAIT]), .d_rvalid(dv[DWAIT]), .d_err(de[DWAIT]),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .c_valid(committed), .c_pc(commit_pc), .t_valid(trapped), .t_pc(trap_pc), .t_cause(cause)
    );

    `define LEGACY_X(n) dut.u_rf.regs[n]
    integer errs = 0;
    task chk(input [255:0] name, input [31:0] got, input [31:0] exp);
        if (got !== exp) begin errs = errs + 1; $display("MISMATCH %0s got=%h exp=%h", name, got, exp); end
    endtask
    initial begin
        for (i = 0; i < 256; i = i + 1) mem[i] = 32'h0000_0013;
        $readmemh("prog.hex", mem);
        void'($value$plusargs("IW=%d", IWAIT)); void'($value$plusargs("DW=%d", DWAIT));
        if (!$value$plusargs("A1=%h", a1) || !$value$plusargs("A2=%h", a2) ||
            !$value$plusargs("A3=%h", a3) || !$value$plusargs("A4=%h", a4) ||
            !$value$plusargs("A_DONE=%h", a_done)) $fatal(1, "symbol plusargs missing");
        trace_fd = $fopen("bus.trace", "w");
        if (!trace_fd || IWAIT < 0 || IWAIT > 3 || DWAIT < 0 || DWAIT > 3)
            $fatal(1, "invalid trace or wait setup");
        repeat (3) @(negedge clk);
        resetn = 1;
        fork
            begin #400000 $fatal(1, "timeout i_addr=%h commit_pc=%h x10=%h x4=%h", iaddr, commit_pc, `LEGACY_X(10), `LEGACY_X(4)); end
            begin
                wait (committed && commit_pc == a_done);
                repeat (4) @(negedge clk);
                chk("minstret", dut.u_csr.instret_cnt[31:0], commits + dut.w_valid);
                chk("trap trace count", traps, EN ? 6 : 0);
                chk("rejected writes", bad_writes, EN ? 2 : 1);
                if (EN && IWAIT == 0 && DWAIT > 0 && !saw_younger_store)
                    $fatal(1, "younger store never reached X while faulting store was in W");
                if (!EN) begin
                    chk("younger store completed", mem['h108 >> 2], `LEGACY_X(1));
                    chk("no traps", `LEGACY_X(10), 0);
                    chk("instructions after errors", `LEGACY_X(4), 3);
                end else begin
                    chk("x4 skipped", `LEGACY_X(4), 0);  chk("traps", `LEGACY_X(10), 6);
                    chk("ld cause", `LEGACY_X(11), 5);   chk("ld mepc", `LEGACY_X(12), a1); chk("ld mtval", `LEGACY_X(13), 32'h300);
                    chk("ld rd kept", `LEGACY_X(3), 32'h7f);
                    chk("st cause", `LEGACY_X(14), 7);   chk("st mepc", `LEGACY_X(15), a2); chk("st mtval", `LEGACY_X(16), 32'h304);
                    chk("if cause", `LEGACY_X(17), 1);   chk("if mepc", `LEGACY_X(18), 32'h200); chk("if mtval", `LEGACY_X(19), 32'h200);
                    chk("good ld", `LEGACY_X(20), 32'h600dbeef);
                    chk("lbu cause", `LEGACY_X(22), 5);  chk("lbu mtval", `LEGACY_X(23), 32'h309); chk("lbu rd kept", `LEGACY_X(21), 0);
                    chk("sh cause", `LEGACY_X(24), 7);   chk("good st/ld", `LEGACY_X(25), 32'h600dbeef);
                    chk("xb cause", `LEGACY_X(26), 1);   chk("xb mepc", `LEGACY_X(27), 32'h282); chk("xb mtval", `LEGACY_X(28), 32'h284);
                end
                $fclose(trace_fd);
                if (errs != 0) $fatal(1, "bus_err mismatches=%0d", errs);
                $display("LEGACY_TEST PASS bus_err IW=%0d DW=%0d EN=%0d", IWAIT, DWAIT, EN);
                $finish;
            end
        join
    end
    `undef LEGACY_X
endmodule

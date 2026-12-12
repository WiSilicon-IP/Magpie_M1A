// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// bus_err: precise access faults from bus error responses (HSR-CPU-05, R10).
// cpu_m1_top #(.BUS_ERR_EN(1)) on a memory model that answers with an error at
//   fetch 0x200, fetch 0x284, data 0x300..0x30f (read and write), data 0x310..0x31f (write only).
// +IW=n / +DW=n add n wait states to every instruction / data access.
// +define+BUS_ERR_OFF : BUS_ERR_EN=0, the error inputs must be ignored (prog.S).
// +define+BUS_ERR_AMO : RV32A=1, errors on the beats of LR / SC / AMO (prog_a.S).
`timescale 1ns/1ps
module tb;
    reg clk = 0, resetn = 0; always #5 clk = ~clk;
    reg [31:0] mem [0:255];
    integer IWAIT = 0, DWAIT = 0, i;
    wire        ireq, dreq, dwe;
    wire [31:0] iaddr, daddr, dwdata;
    wire [3:0]  dstrb;
    reg  [3:0]  ic = 0, dc = 0;
    wire irdy = ireq && (ic == IWAIT);
    wire drdy = dreq && (dc == DWAIT);
    always @(posedge clk) begin
        ic <= (resetn && ireq === 1'b1 && !irdy) ? ic + 1 : 0;
        dc <= (resetn && dreq === 1'b1 && !drdy) ? dc + 1 : 0;
    end
    wire ierr = irdy && (iaddr[31:2] == 30'h080 || iaddr[31:2] == 30'h0A1);
    wire derr = drdy && (daddr[31:4] == 28'h030 || (daddr[31:4] == 28'h031 && dwe));
    integer bad_writes = 0;
    always @(posedge clk) if (drdy && dwe) begin
        if (derr) bad_writes = bad_writes + 1;         // the slave rejects it: memory unchanged
        else for (i = 0; i < 4; i = i + 1) if (dstrb[i]) mem[daddr[9:2]][8*i +: 8] <= dwdata[8*i +: 8];
    end
`ifdef BUS_ERR_OFF
    localparam EN = 0;
`else
    localparam EN = 1;
`endif
`ifdef BUS_ERR_AMO
    localparam A = 1;
`else
    localparam A = 0;
`endif
    cpu_m1_top #(.BUS_ERR_EN(EN), .RV32A(A)) dut (
        .clk(clk), .resetn(resetn), .reset_pc(32'h0),
        .ibus_req(ireq), .ibus_addr(iaddr), .ibus_ready(irdy),
        .ibus_rdata((ierr && EN) ? 32'hdead_dead : mem[iaddr[9:2]]), .ibus_err(ierr),
        .dbus_req(dreq), .dbus_addr(daddr), .dbus_we(dwe), .dbus_wstrb(dstrb), .dbus_wdata(dwdata),
        .dbus_ready(drdy), .dbus_rdata((derr && !dwe && EN) ? 32'hbad0_bad0 : mem[daddr[9:2]]), .dbus_err(derr),
        .irq_external_pulse(1'b0), .mtip(1'b0), .msip(1'b0), .meip(1'b0),
        .dm_halt_req(1'b0), .dm_resume_req(1'b0), .dm_acc_en(1'b0), .dm_acc_write(1'b0),
        .dm_acc_regno(16'b0), .dm_acc_wdata(32'b0), .nmi_i(1'b0),
        .bp_ext_taken_i(1'b0), .bp_ext_target_i(32'h0));
    `define X(n) dut.u_core.u_rfu.regs[n]
    integer errs = 0;
    task chk(input [255:0] name, input [31:0] got, input [31:0] exp);
        if (got !== exp) begin errs = errs + 1; $display("MISMATCH %0s got=%h exp=%h", name, got, exp); end
    endtask
    reg [31:0] a1, a2, a3, a4, a_done;
    initial begin
        for (i = 0; i < 256; i = i + 1) mem[i] = 32'h0000_0013;
        $readmemh("prog.hex", mem);
        void'($value$plusargs("IW=%d", IWAIT)); void'($value$plusargs("DW=%d", DWAIT));
        if (!$value$plusargs("A1=%h", a1) || !$value$plusargs("A2=%h", a2) ||
            !$value$plusargs("A3=%h", a3) || !$value$plusargs("A4=%h", a4) ||
            !$value$plusargs("A_DONE=%h", a_done)) $fatal(1, "symbol plusargs missing");
        #22 resetn = 1;
        fork
            begin #400000 $fatal(1, "timeout if_pc=%h wbpc=%h x10=%h x4=%h", dut.u_core.if_pc, dut.u_core.ex_wb_pc_r, `X(10), `X(4)); end
            begin
                wait (dut.u_core.wb_instr_retired && dut.u_core.ex_wb_pc_r == a_done);
                repeat (4) @(negedge clk);
`ifdef BUS_ERR_OFF
                // errors ignored: no trap, every "must be skipped" instruction ran
                chk("no traps", `X(10), 0);
                if (`X(4) == 0) begin errs = errs + 1; $display("MISMATCH skipped instructions did not run"); end
`elsif BUS_ERR_AMO
                chk("x4 skipped", `X(4), 0);    chk("traps", `X(10), 4);
                chk("lr cause", `X(11), 5);     chk("lr mepc", `X(12), a1);  chk("lr mtval", `X(13), 32'h300);
                chk("amo ld cause", `X(14), 7); chk("amo ld mtval", `X(15), 32'h300);
                chk("amo st cause", `X(16), 7); chk("amo st mtval", `X(17), 32'h310);
                chk("sc cause", `X(18), 7);     chk("sc mepc", `X(19), a4);
                chk("rd kept x3", `X(3), 32'h7f); chk("rd kept x22", `X(22), 32'h55);
                chk("lr ok", `X(21), 32'h0000_0013);
                chk("good amo rd", `X(23), 32'h600dbeef); chk("good amo mem", `X(25), 32'h600dbef4);
                chk("rejected writes", bad_writes, 2);
`else
                chk("x4 skipped", `X(4), 0);  chk("traps", `X(10), 6);
                chk("ld cause", `X(11), 5);   chk("ld mepc", `X(12), a1); chk("ld mtval", `X(13), 32'h300);
                chk("ld rd kept", `X(3), 32'h7f);
                chk("st cause", `X(14), 7);   chk("st mepc", `X(15), a2); chk("st mtval", `X(16), 32'h304);
                chk("if cause", `X(17), 1);   chk("if mepc", `X(18), 32'h200); chk("if mtval", `X(19), 32'h200);
                chk("good ld", `X(20), 32'h600dbeef);
                chk("lbu cause", `X(22), 5);  chk("lbu mtval", `X(23), 32'h309); chk("lbu rd kept", `X(21), 0);
                chk("sh cause", `X(24), 7);   chk("good st/ld", `X(25), 32'h600dbeef);
                chk("xb cause", `X(26), 1);   chk("xb mepc", `X(27), 32'h282); chk("xb mtval", `X(28), 32'h284);
                chk("rejected writes", bad_writes, 2);
`endif
                if (errs == 0) $display("LEGACY_TEST PASS bus_err IW=%0d DW=%0d EN=%0d A=%0d", IWAIT, DWAIT, EN, A);
                else           $display("LEGACY_TEST FAIL bus_err IW=%0d DW=%0d errs=%0d", IWAIT, DWAIT, errs);
                $finish;
            end
        join
    end
endmodule

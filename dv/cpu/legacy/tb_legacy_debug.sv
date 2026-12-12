// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
`timescale 1ns/1ps
module tb_legacy_debug;
    localparam [15:0] DCSR=16'h7b0, DPC=16'h7b1, TSEL=16'h7a0, TD1=16'h7a1, TD2=16'h7a2;
    localparam [31:0] NOP=32'h13, LOOP=32'h6f, WFI=32'h10500073, EBREAK=32'h00100073;
    bit clk, resetn, halt_req, resume_req, acc_en, acc_write, irq, timer;
    bit deny_i, hold_i, hold_d, fetch_error, use_adapter;
    bit i_rvalid, d_rvalid, i_pending, d_pending, i_err, i_saved_err;
    bit i_gnt, d_gnt;
    wire i_req, d_req, d_we, c_valid, t_valid, halted, acc_err, sleeping;
    wire [31:0] i_addr, d_addr, d_wdata, c_pc, c_insn, t_pc, t_cause, acc_rdata;
    wire [3:0] d_be;
    reg [15:0] regno;
    reg [31:0] acc_wdata, i_rdata, d_rdata, i_saved, d_saved;
    reg [31:0] mem[0:4095];
    integer commits[0:8191], requests[0:8191], reads, stores, traps;
    reg [31:0] last_trap_pc, last_cause, signature;
    string scenario;

    always #5 clk = ~clk;
    assign i_gnt = resetn && !deny_i && (!i_pending || !hold_i);
    assign d_gnt = resetn && (!d_pending || !hold_d);

    wire adapter_gnt, adapter_rvalid, adapter_req;
    wire [31:0] adapter_addr, adapter_rdata;
    ibus_pipe2legacy adapter (
        .clk(clk), .rst_n(resetn), .m_req(use_adapter && i_req), .m_addr(i_addr),
        .m_gnt(adapter_gnt), .m_rvalid(adapter_rvalid), .m_rdata(adapter_rdata), .m_err(),
        .s_req(adapter_req), .s_addr(adapter_addr), .s_ready(!hold_i),
        .s_rdata(mem[adapter_addr[13:2]]), .s_err(1'b0));

    core #(.DEBUG_EN(1), .RV32A(1), .PMP_ENTRIES(8), .BUS_ERR_EN(1)) dut (
        .clk(clk), .resetn(resetn),
        .i_req(i_req), .i_addr(i_addr), .i_gnt(use_adapter ? adapter_gnt : i_gnt),
        .i_rvalid(use_adapter ? adapter_rvalid : i_rvalid), .i_rdata(use_adapter ? adapter_rdata : i_rdata), .i_err(i_err),
        .d_req(d_req), .d_addr(d_addr), .d_we(d_we), .d_be(d_be), .d_wdata(d_wdata),
        .d_gnt(d_gnt), .d_rvalid(d_rvalid), .d_rdata(d_rdata), .d_err(1'b0),
        .mtip(timer), .meip(irq), .msip(1'b0), .irq_external_pulse(1'b0),
        .c_valid(c_valid), .c_pc(c_pc), .c_insn(c_insn), .c_rd(), .c_wdata(),
        .t_valid(t_valid), .t_pc(t_pc), .t_cause(t_cause), .t_stop(), .core_wfi(sleeping),
        .dm_halt_req(halt_req), .dm_resume_req(resume_req), .dm_hart_halted(halted),
        .dm_acc_en(acc_en), .dm_acc_write(acc_write), .dm_acc_regno(regno),
        .dm_acc_wdata(acc_wdata), .dm_acc_rdata(acc_rdata), .dm_acc_err(acc_err));

    always @(posedge clk) begin
        i_rvalid <= resetn && i_pending && !hold_i;
        d_rvalid <= resetn && d_pending && !hold_d;
        if (!resetn) begin
            i_pending <= 0;
            d_pending <= 0;
        end else begin
            if (i_pending && !hold_i) begin
                i_rdata <= i_saved;
                i_err <= i_saved_err;
                i_pending <= 0;
            end
            if (!use_adapter && i_req && i_gnt) begin
                i_saved <= mem[i_addr[13:2]];
                i_saved_err <= fetch_error && i_addr == 4;
                i_pending <= 1;
            end
            if (d_pending && !hold_d) begin
                d_rdata <= d_saved;
                d_pending <= 0;
            end
            if (d_req && d_gnt) begin
                d_saved <= mem[d_addr[13:2]];
                d_pending <= 1;
                requests[dut.x_pc[13:1]]++;
                if (d_we) begin
                    stores++;
                    if (d_addr == 'h3f0) signature = d_wdata;
                    for (int b=0; b<4; b++)
                        if (d_be[b]) mem[d_addr[13:2]][8*b+:8] <= d_wdata[8*b+:8];
                end else reads++;
                $display("OBI pc=%h addr=%h we=%b data=%h", dut.x_pc, d_addr, d_we, d_wdata);
            end
            if (c_valid) begin
                commits[c_pc[13:1]]++;
                if (commits[c_pc[13:1]] == 1) $display("COMMIT pc=%h insn=%h", c_pc, c_insn);
            end
            if (t_valid) begin
                traps++;
                last_trap_pc = t_pc;
                last_cause = t_cause;
                $display("TRAP pc=%h cause=%h mtval=%h", t_pc, t_cause, dut.trap_mtval);
            end
            if (dut.step_arm && sleeping) $fatal(1,"stepped instruction entered WFI sleep");
            if (halted && (c_valid || t_valid || i_req || d_req))
                $fatal(1, "architectural activity while halted");
        end
    end

    task automatic check(input string label, input logic [31:0] got, expected);
        if (got !== expected) $fatal(1, "%s got=%08h expected=%08h", label, got, expected);
        $display("CHECK %s = %08h", label, got);
    endtask

    task automatic init;
        @(negedge clk);
        resetn=0; halt_req=0; resume_req=0; irq=0; timer=0; acc_en=0;
        deny_i=0; hold_i=0; hold_d=0; fetch_error=0;
        reads=0; stores=0; traps=0; signature=0; use_adapter=0;
        foreach (mem[i]) mem[i]=NOP;
        foreach (commits[i]) begin commits[i]=0; requests[i]=0; end
        repeat (4) @(negedge clk);
    endtask

    task automatic access_reg(input bit write, input logic [15:0] addr,
                              input logic [31:0] data, output logic [31:0] result,
                              input bit expected_error=0);
        @(negedge clk);
        acc_en=1; acc_write=write; regno=addr; acc_wdata=data;
        #1;
        if (acc_err !== expected_error)
            $fatal(1, "abstract %h write=%b err=%b expected=%b", addr, write, acc_err, expected_error);
        result=acc_rdata;
        @(negedge clk);
        acc_en=0;
    endtask

    task automatic wr(input logic [15:0] addr, input logic [31:0] data);
        logic [31:0] unused;
        access_reg(1, addr, data, unused);
    endtask

    task automatic rd_check(input logic [15:0] addr, input logic [31:0] data,
                            input logic [31:0] mask='1);
        logic [31:0] value;
        access_reg(0, addr, 0, value);
        check($sformatf("abstract %04h mask=%08h", addr, mask), value & mask, data);
    endtask

    task automatic expect_halt(input logic [31:0] pc, input int cause);
        wait (halted);
        rd_check(DPC, pc);
        rd_check(DCSR, cause << 6, 'h1c0);
    endtask

    task automatic start_halted;
        halt_req=1;
        resetn=1;
        wait (halted);
        @(negedge clk);
        halt_req=0;
        rd_check(DPC, 0);
    endtask

    task automatic resume;
        @(negedge clk);
        resume_req=1;
        @(negedge clk);
        resume_req=0;
    endtask

    task automatic slot(input int index, input logic [31:0] mode, address);
        wr(TSEL, index);
        wr(TD2, address);
        wr(TD1, mode);
    endtask

    task automatic wait_x(input logic [31:0] pc);
        do @(negedge clk); while (!(dut.x_valid && dut.x_pc == pc));
    endtask

    task automatic wait_trap(input logic [31:0] pc, cause);
        wait (traps != 0);
        @(negedge clk);
        check("trap PC", last_trap_pc, pc);
        check("trap cause", last_cause, cause);
        check("faulting PC commits", commits[pc[13:1]], 0);
    endtask

    task automatic basic_triggers;
        logic [31:0] ignored;
        init();
        mem[0]='h02930001; // c.nop followed by a cross-word addi x5,x0,0x55
        mem[1]='h00010550;
        mem[2]=LOOP;
        start_halted();
        slot(0, 'h60001044, 2);
        resume();
        expect_halt(2, 2);
        rd_check('h1005, 0);
        check("cross-word target commits", commits[1], 0);
        wr(DCSR, 4);
        resume();
        expect_halt(6, 4);
        rd_check('h1005, 'h55);
        check("cross-word instruction committed once", commits[1], 1);

        init();
        mem[0]='h02000093; // addi x1,x0,0x20
        mem[1]='h0aa00113; // addi x2,x0,0xaa
        mem[2]='h0020a023; // sw x2,0(x1)
        mem[3]='h0000a183; // lw x3,0(x1)
        mem[4]=LOOP;
        mem[8]=0;
        start_halted();
        slot(1, 'h60001044, 4);
        resume();
        expect_halt(4, 2);
        rd_check('h1002, 0);
        slot(2, 'h60031042, 'h20);
        resume();
        expect_halt(8, 2);
        check("triggered store has no OBI beat", stores, 0);
        slot(3, 'h60031041, 'h20);
        resume();
        expect_halt(12, 2);
        check("older store completed", mem[8], 'haa);
        check("triggered load has no OBI beat", reads, 0);
        rd_check('h1003, 0);
        wr(DCSR, 4);
        resume();
        expect_halt(16, 4);
        rd_check('h1003, 'haa);

        // Abstract WARL, slot bounds, and read-only tinfo.
        wr(TSEL, 99);
        rd_check(TSEL, 3);
        wr('h7a4, 0);
        rd_check('h7a4, 'h40);
        wr(TD1, 'h50000000);
        rd_check(TD1, 0);
        wr(TSEL, 0);
        wr(TD1, 'h680f3fc7);
        rd_check(TD1, 'h68070044);
        access_reg(0, 'h2000, 0, ignored, 1);

        for (int index=2; index<=3; index++) begin
            init();
            mem[0]='h0000c183; // lbu, wrong size for word watchpoint
            mem[1]='h0000a183; // lw, matches the watchpoint
            mem[2]=LOOP;
            mem['h40]='h12345678;
            start_halted();
            wr('h1001, 'h100);
            slot(index, 'h60031041, 'h100);
            resume();
            expect_halt(4, 2);
            check("byte access does not match word watchpoint", requests[0], 1);
            check("matched load is held before OBI", requests[2], 0);
            rd_check('h1003, 'h78);
            wr(DCSR, 4);
            resume();
            expect_halt(8, 4);
            rd_check('h1003, 'h12345678);
        end
    endtask

    task automatic dual_trigger;
        init();
        mem[0]='h0000a183;
        start_halted();
        wr('h1001, 'h100);
        slot(0, 'h60001044, 0);
        slot(2, 'h60001041, 'h100);
        resume();
        wait_x(0);
        check("dual X match", {30'b0,dut.trig_x_hit,dut.trig_m_hit}, 3);
        expect_halt(0, 2);
        check("dual match suppressed load", reads, 0);
        wr(TSEL, 0);
        rd_check(TD1, 'h00400000, 'h00400000);
        wr(TSEL, 2);
        rd_check(TD1, 0, 'h00400000);
    endtask

    task automatic ras_trigger;
        init();
        mem[0]='h008000ef; // call at 0 pushes 4 onto RAS
        mem[1]='h07a00493; // wrong-path marker
        mem[2]='h02000093; // actual return target 0x20
        mem[5]='h00008067;
        mem[8]=LOOP;
        start_halted();
        slot(0, 'h60001044, 'h14);
        resume();
        wait_x('h14);
        check("return was RAS predicted", dut.x_pras, 1);
        check("RAS target differs at return", dut.x_mispred, 1);
        expect_halt('h14, 2);
        check("return did not retire", commits[10], 0);
        wr(TD1, 0);
        slot(1, 'h60001044, 4);
        slot(0, 'h60001044, 'h20);
        resume();
        expect_halt('h20, 2);
        check("return retired once", commits[10], 1);
        rd_check('h1009, 0);
    endtask

    task automatic abstract_regs(input bit sweep);
        logic [31:0] value, pattern, mask;
        logic [15:0] addr, csrs[0:8];
        init();
        mem[0]='h12300093;
        mem[1]='h00000463; // taken branch to 12
        mem[2]='h07a00493;
        mem[3]='h00400213;
        mem[4]=LOOP;
        start_halted();
        wr(DPC, 0);
        slot(0, 'h60001044, 12);
        resume();
        access_reg(0, 'h1001, 0, value, 1);
        expect_halt(12, 2);
        rd_check('h1001, 'h123);
        rd_check('h1004, 0);
        rd_check('h1009, 0);
        wr(TD1, 0);
        wr(DPC, 4);
        wr(DCSR, 4);
        resume();
        expect_halt(12, 4);
        check("stepped taken branch retires once per execution", commits[2], 2);
        rd_check('h1009, 0);
        wr('h1002, 'hcafef00d);
        rd_check('h1002, 'hcafef00d);
        wr(DCSR, 4);
        resume();
        expect_halt(16, 4);
        rd_check('h1004, 4);
        check("stepped marker retires once", commits[6], 1);
        access_reg(0, 'h2000, 0, value, 1);
        wr('h1000, '1);
        rd_check('h1000, 0);
        wr('h7b2, 'haaaaaaaa); rd_check('h7b2, 'haaaaaaaa);
        wr('h7b2, 'h55555555); rd_check('h7b2, 'h55555555);
        wr(DCSR, 'h8000); rd_check(DCSR, 'h8000, 'h8000);
        if (sweep) begin
            csrs = '{16'h305,16'h340,16'h341,16'h342,16'h343,16'h7b2,16'h7b3,DPC,DCSR};
            for (int r=1; r<32; r++)
                for (int b=0; b<32; b++) begin
                    pattern=32'b1 << b;
                    wr(16'h1000+r, pattern); rd_check(16'h1000+r, pattern);
                    wr(16'h1000+r, ~pattern); rd_check(16'h1000+r, ~pattern);
                end
            foreach (csrs[c]) begin
                addr=csrs[c];
                mask=(addr=='h305) ? 'hfffffffc : (addr=='h341 || addr==DPC) ? 'hfffffffe :
                     (addr==DCSR) ? 'h8804 : '1;
                for (int b=0; b<32; b++) begin
                    pattern=32'b1 << b;
                    wr(addr, pattern); rd_check(addr, pattern & mask, mask);
                    wr(addr, ~pattern); rd_check(addr, ~pattern & mask, mask);
                end
            end
            wr('h3a0, 'h55555555); rd_check('h3a0, 'h15151515);
            wr('h3a1, 'h55555555); rd_check('h3a1, 'h15151515);
            wr('h3a0, 0); wr('h3a1, 0);
            for (int r=0; r<8; r++)
                for (int b=0; b<32; b++) begin
                    pattern=32'b1 << b;
                    wr(16'h3b0+r, pattern); rd_check(16'h3b0+r, pattern);
                    wr(16'h3b0+r, ~pattern); rd_check(16'h3b0+r, ~pattern);
                end
            wr('h300, 'h88); rd_check('h300, 'h1888);
            wr('h300, 0); rd_check('h300, 'h1800);
            wr('h304, 'h888); rd_check('h304, 'h888);
            wr('h304, 0); rd_check('h304, 0);
            rd_check('h344, 0);
            rd_check('h7a4, 'h40);
            rd_check('hfff, 0);
        end
    endtask

    task automatic ebreak_case;
        init();
        mem[0]=EBREAK;
        resetn=1;
        wait_trap(0, 3);
        check("ordinary EBREAK did not enter debug", halted, 0);
        init();
        mem[0]=EBREAK;
        start_halted();
        wr(DCSR, 'h8000);
        resume();
        expect_halt(0, 1);
        check("debug EBREAK raises no machine trap", traps, 0);
        check("debug EBREAK does not retire", commits[0], 0);
        mem[1]='h05500293;
        wr(DPC, 4);
        wr(DCSR, 'h8004);
        resume();
        expect_halt(8, 4);
        rd_check('h1005, 'h55);
    endtask

    task automatic priority_case;
        // An accepted load must complete while halt and step become pending.
        for (int selected=1; selected<=4; selected++) begin
            init();
            mem[0]='h10002083;
            mem[1]=(selected<=2) ? EBREAK : NOP;
            start_halted();
            wr(DCSR, 'h8004);
            if (selected==2) slot(0, 'h60001044, 4);
            hold_d=1;
            resume();
            wait (d_pending);
            @(negedge clk);
            if (selected!=4) halt_req=1;
            @(negedge clk);
            halt_req=0;
            hold_d=0;
            expect_halt(4, selected);
            check("next instruction suppressed", commits[2], 0);
        end

        init();
        start_halted();
        wr(DCSR, 4);
        resume();
        wait_x(4);
        halt_req=1;
        expect_halt(4, 3);
        halt_req=0;
    endtask

    task automatic stepie_case;
        for (int enabled=0; enabled<2; enabled++) begin
            init();
            start_halted();
            wr('h305, 'h100); wr('h304, 'h800); wr('h300, 8);
            wr(DPC, 'h40); wr(DCSR, enabled ? 'h804 : 4);
            irq=1;
            resume();
            expect_halt(enabled ? 'h100 : 'h44, 4);
            check("step IRQ traps", traps, enabled);
            if (enabled) begin
                check("step IRQ saved interrupted PC", last_trap_pc, 'h40);
                check("external IRQ cause", last_cause, 'h8000000b);
                check("handler not executed in this step", commits['h80], 0);
            end else check("masked step retired the instruction", commits['h20], 1);
        end

        init();
        mem[0]='hffffffff;
        start_halted();
        wr('h305, 'h100); wr(DCSR, 4);
        resume();
        expect_halt('h100, 4);
        wait_trap(0, 2);
        check("handler does not retire after a synchronous step trap", commits['h80], 0);
    endtask

    task automatic irq_debug_case;
        init();
        mem[0]=LOOP;
        mem[1]='h00128293;
        start_halted();
        wr('h305, 'h100); wr('h304, 'h800); wr('h300, 8);
        slot(0, 'h60001044, 4);
        wr(DPC, 4);
        irq=1;
        repeat (5) @(negedge clk);
        check("IRQ masked during debug", traps, 0);
        resume();
        wait_trap(4, 'h8000000b);
        @(negedge clk);
        irq=0;
        halt_req=1;
        @(negedge clk);
        halt_req=0;
        wait (halted);
        rd_check(DCSR, 'hc0, 'h1c0);
        rd_check('h341, 4);

        init();
        mem[0]=EBREAK;
        start_halted();
        wr(DCSR, 'h8000);
        wr('h305, 'h100); wr('h304, 'h800); wr('h300, 8);
        irq=1;
        resume();
        wait_trap(0, 'h8000000b);
    endtask

    task automatic mret_case;
        init();
        mem[0]='h30200073;
        start_halted();
        wr('h341, 'h100);
        expect_halt(0, 3);
        wr(DCSR, 4);
        resume();
        expect_halt('h100, 4);
        check("MRET retired once", commits[0], 1);
        check("MRET target did not retire", commits['h80], 0);

        wr(DCSR, 0);
        wr(DPC, 0);
        hold_i=1;
        resume();
        wait (i_pending);
        @(negedge clk);
        halt_req=1;
        @(negedge clk);
        halt_req=0;
        hold_i=0;
        expect_halt(0, 3);
        check("halt before MRET", commits[0], 1);
    endtask

    task automatic resume_stall;
        init();
        use_adapter=1;
        mem[1]='h07a00493; // stale response would write x9 if allowed to execute
        mem['h40]='h02300193;
        mem['h41]=LOOP;
        start_halted();
        slot(0, 'h60001044, 0);
        resume();
        wait (adapter_req && adapter_addr == 4);
        hold_i=1;
        expect_halt(0, 2);
        check("adapter still holds stale request", adapter_req, 1);
        check("stale request address", adapter_addr, 4);
        wr(TD1, 0);
        wr(DPC, 'h100);
        wr(DCSR, 4);
        resume();
        check("resume pulse leaves debug while adapter busy", halted, 0);
        repeat (5) @(negedge clk);
        check("held request address stays stable", adapter_addr, 4);
        check("resume target waits for adapter", commits['h80], 0);
        hold_i=0;
        expect_halt('h104, 4);
        rd_check('h1003, 'h23);
        rd_check('h1009, 0);
        check("resume target retires once", commits['h80], 1);
    endtask

    task automatic resume_running;
        init();
        resetn=1;
        wait (commits[4] > 0);
        resume();
        repeat (12) @(negedge clk);
        check("running resume request ignored", halted, 0);
        check("no machine trap after unsolicited resume", traps, 0);
        check("unsolicited resume did not restart at reset DPC", commits[0], 1);
        if (commits[8] != 1) $fatal(1,"instruction stream did not continue");
    endtask

    task automatic wfi_case(input bit with_irq, stepped, stalled, mie);
        init();
        mem[0]=WFI;
        mem[1]='h00500113;
        mem[2]=LOOP;
        mem['h40]='h00700193;
        mem['h41]=LOOP;
        start_halted();
        wr('h305, 'h100); wr('h304, 'h80); wr('h300, mie ? 8 : 0);
        if (stepped) begin
            wr(DCSR, 4);
            resume();
            expect_halt(4, 4);
            check("WFI step retired", commits[0], 1);
            check("WFI step did not execute successor", commits[2], 0);
            check("WFI step did not sleep", sleeping, 0);
            return;
        end
        resume();
        if (stalled) begin
            wait (i_pending && i_addr == 4);
            deny_i=1; // WFI is in flight and the successor has no fetch grant
        end
        wait (sleeping);
        repeat (5) begin
            @(negedge clk);
            check("WFI bus quiet", {30'b0,i_req,d_req}, 0);
            check("WFI sleeps before retirement", commits[0], 0);
        end
        timer=with_irq;
        halt_req=!stalled || !with_irq;
        #1;
        check("combinational WFI wake", sleeping, 0);
        if (stalled) begin
            repeat (5) @(negedge clk);
            check("no halt before next X boundary", halted, 0);
            check("WFI commits despite fetch stall", commits[0], 1);
            deny_i=0;
        end
        if (halt_req) begin
            expect_halt(with_irq && mie ? 'h100 : 4, 3);
            halt_req=0;
        end else wait (commits[(mie ? 'h100 : 4)>>1] != 0);
        check("WFI retired exactly once", commits[0], 1);
        check("timer IRQ count", traps, (with_irq && mie) ? 1 : 0);
        if (with_irq && mie) begin
            check("timer IRQ cause", last_cause, 'h80000007);
            check("timer IRQ saves WFI successor", last_trap_pc, 4);
        end
    endtask

    task automatic trigger_stall;
        for (int kind=0; kind<3; kind++) begin
            init();
            mem[0]='h10002083; // older load into x1 with a held response
            mem[1]=(kind==0) ? 'h34001073 : (kind==1) ? 'h0000a183 : 'h0000a1af;
            mem['h40]='h180;
            start_halted();
            wr('h340, 'h55);
            if (kind==2) slot(2, 'h60001042, 'h180);
            else slot(0, 'h60001044, 4);
            hold_d=1;
            resume();
            wait_x(4);
            repeat (5) @(negedge clk);
            check("older load still holds entry", halted, 0);
            check("younger OBI beats before release", requests[2], 0);
            hold_d=0;
            expect_halt(4, 2);
            rd_check('h1001, 'h180);
            rd_check('h340, 'h55);
            check("younger instruction has no commit", commits[2], 0);
            check("triggered instruction has no OBI beat", requests[2], 0);
        end
        for (int kind=0; kind<2; kind++) begin
            init();
            mem[1]=kind ? 'h34001073 : 'h0000a183;
            fetch_error=1;
            start_halted();
            wr('h340, 'h55); wr('h1001, 'h100); wr('h305, 'h180);
            resume();
            wait_trap(4, 1);
            check("fetch fault suppresses LSU", requests[2], 0);
            check("fetch fault suppresses CSR write", dut.u_csr.mscratch, 'h55);
        end

        init();
        mem[0]='h0020a1af; // amoadd.w x3,x2,(x1)
        mem[1]=LOOP;
        mem['h40]=10;
        start_halted();
        wr('h1001, 'h100); wr('h1002, 1);
        slot(2, 'h60001041, 'h100); // load-only watchpoint from the legacy case
        resume();
        wait (halted || requests[0] != 0);
        @(negedge clk);
        check("load watchpoint suppresses AMO read beat", requests[0], 0);
        expect_halt(0, 2);
        rd_check('h1003, 0);
    endtask

    task automatic atomic_trigger;
        init();
        mem[0]='h1000a12f; // lr.w x2,(x1)
        mem[1]='h1820a1af; // sc.w x3,x2,(x1)
        mem[2]=LOOP;
        mem['h40]=10;
        start_halted();
        wr('h1001, 'h100);
        slot(0, 'h60001044, 4);
        resume();
        expect_halt(4, 2);
        check("trigger suppresses SC", requests[2], 0);
        rd_check('h1002, 10);
        // Leave the trigger armed to exercise one-shot suppression on resume.
        wr(DCSR, 4);
        resume();
        expect_halt(8, 4);
        // Debug entry clears the reservation (as M1A v1.x): the resumed SC fails, no store.
        rd_check('h1003, 1);
        check("resumed SC does not write", stores, 0);

        init();
        mem[0]='h0020a22f;
        mem[1]='h0020a2af;
        mem[2]='h0020a32f;
        mem[3]=LOOP;
        mem['h40]=10;
        start_halted();
        wr('h1001, 'h100); wr('h1002, 1);
        slot(0, 'h60001044, 4);
        resume();
        expect_halt(4, 2);
        rd_check('h1004, 10); rd_check('h1005, 0); rd_check('h1006, 0);
        check("older AMO read/write beats", requests[0], 2);
        check("triggered and younger AMOs issue no beats", requests[2]+requests[4], 0);
        check("older AMO update", mem['h40], 11);
        wr(TD1, 0);
        wr(DCSR, 4);
        resume();
        expect_halt(8, 4);
        rd_check('h1005, 11);
        check("resumed AMO update", mem['h40], 12);
        check("younger AMO still suppressed", requests[4], 0);
    endtask

    task automatic atomic_halt_trap;
        for (int sc=0; sc<2; sc++)
            for (int fault=0; fault<2; fault++) begin
                init();
                mem[0]=sc ? 'h1000a1af : 'h0000a183;
                mem[1]=fault ? 'hffffffff : NOP;
                mem[2]=sc ? 'h1820a22f : 'h0020a22f;
                mem['h40]=10;
                start_halted();
                wr('h1001, 'h100); wr('h1002, 1); wr('h305, 'h180);
                hold_d=1;
                resume();
                wait_x(4);
                if (!fault) halt_req=1;
                @(negedge clk);
                halt_req=0;
                hold_d=0;
                if (fault) wait_trap(4, 2);
                else expect_halt(4, 3);
                check("older load or LR finished", commits[0], 1);
                check("no younger AMO/SC request", requests[4], 0);
                check("no younger AMO/SC store", stores, 0);
            end

        // Halt arrives after the AMO read beat. Both beats and retirement precede entry.
        init();
        mem[0]='h0020a22f;
        mem['h40]=10;
        start_halted();
        wr('h1001, 'h100); wr('h1002, 1);
        hold_d=1;
        resume();
        wait (d_pending);
        @(negedge clk);
        halt_req=1;
        @(negedge clk);
        halt_req=0;
        hold_d=0;
        expect_halt(4, 3);
        check("started AMO completed both beats", requests[0], 2);
        check("started AMO committed", commits[0], 1);
        check("started AMO updated memory", mem['h40], 11);
    endtask

    task automatic csr_illegal;
        logic [31:0] instruction;
        for (int addr='h7b0; addr<='h7b3; addr++)
            for (int op=1; op<8; op++) begin
                if (op==4) continue;
                init();
                instruction=(addr<<20) | (op<<12) | 'hf3;
                mem[0]=instruction;
                resetn=1;
                wait_trap(0, 2);
                check("machine mcause", dut.u_csr.mcause_reg, 2);
                check("machine mtval", dut.u_csr.mtval_reg, instruction);
            end
        init();
        start_halted();
        wr(DCSR, 'h8804); rd_check(DCSR, 'h8804, 'h8804);
        for (int addr='h7b1; addr<='h7b3; addr++) begin
            wr(addr, 'h12345678); rd_check(addr, 'h12345678);
        end
    endtask

    task automatic csr_bypass;
        logic [31:0] old_val, new_val;
        for (int gap=0; gap<4; gap++) begin
            init();
            old_val='h1234+gap;
            new_val='h5678+gap;
            mem[0]='h7a209173; // csrrw x2,tdata2,x1
            mem[gap+1]='h7a2021f3; // csrr x3,tdata2
            mem[gap+2]='h7a131273; // csrrw x4,tdata1,x6
            mem[2*gap+3]='h7a1022f3; // csrr x5,tdata1
            mem[2*gap+4]=LOOP;
            start_halted();
            wr(TD2, old_val); wr('h1001,new_val);
            wr(TD1, 'h60001040); wr('h1006, 'h60000044);
            slot(1, 'h60001044, 4*(2*gap+4));
            wr(TSEL, 0);
            resume();
            expect_halt(4*(2*gap+4), 2);
            rd_check('h1002, old_val);
            rd_check('h1003, new_val);
            rd_check('h1004, 'h60001040);
            rd_check('h1005, 'h60000044);
            rd_check(TD2, new_val);
            wr('h7a4, 'h1234);
            rd_check('h7a4, 'h40);
        end
    endtask

    task automatic legacy_firmware(input bit dret);
        logic [31:0] unused;
        init();
        $readmemh("firmware.hex", mem);
        resetn=1;
        if (dret) access_reg(1, 'h340, 'hbeef, unused, 1);
        wait (signature != 0);
        @(negedge clk);
        check("legacy firmware signature", signature, 1);
        check("legacy firmware trap count", traps, dret);
        if (dret) begin
            check("DRET outside debug causes illegal instruction", last_cause, 2);
            check("DRET did not retire", commits[last_trap_pc[13:1]], 0);
            check("cross-word instruction retired", commits[(last_trap_pc-6)>>1], 1);
            check("compressed return retired", commits[(last_trap_pc-2)>>1], 1);
            check("running abstract write had no effect", dut.u_csr.mscratch, 0);
        end
        if (dret) begin
            init();
            mem[0]='h10002083; // older load holds W
            mem[1]='h34011073; // csrw mscratch,x2
            mem[2]='h7b200073; // DRET
            start_halted();
            wr('h1002, 'h1234); wr('h305, 'h180);
            hold_d=1;
            resume();
            wait_x(4);
            repeat (4) @(negedge clk);
            check("held CSR has no effect", dut.u_csr.mscratch, 0);
            check("held CSR does not retire", commits[2], 0);
            hold_d=0;
            wait_trap(8, 2);
            check("older CSR applies before DRET trap", dut.u_csr.mscratch, 'h1234);
            check("older CSR retires once", commits[2], 1);
        end
    endtask

    initial begin
        if (!$value$plusargs("case=%s", scenario)) $fatal(1,"missing case");
        case (scenario)
            "cnd_c_trigger", "dbg2_trigger": begin basic_triggers(); csr_bypass(); end
            "dbg_trigger_slots", "debug_trigger": basic_triggers();
            "cnd_c_trigger_pipe": begin legacy_firmware(0); csr_bypass(); end
            "trigger_mmode": legacy_firmware(0);
            "cnd_e_dret", "cnd_g_dret": legacy_firmware(1);
            "line_csr_bypass": csr_bypass();
            "cnd_e_dual_trigger": dual_trigger();
            "cnd_e_ras_trigger": ras_trigger();
            "cnd_e_resume": resume_running();
            "fv_dbg_resume_stall": resume_stall();
            "cnd_f_debug_irq": irq_debug_case();
            "cnd_g_triggerstall": trigger_stall();
            "cnd_e_amo_trigger": atomic_trigger();
            "dbg_abstract", "debug_mvd": abstract_regs(scenario=="dbg_abstract");
            "dbg_cause_priority": priority_case();
            "dbg_csr_mmode_illegal": csr_illegal();
            "dbg_ebreak": begin basic_triggers(); ebreak_case(); end
            "dbg_step_stepie": stepie_case();
            "fv_amo_halt_trap": atomic_halt_trap();
            "fv_dbg_mret_dpc": mret_case();
            "wfi_debug_haltreq": wfi_case(0,0,0,0);
            "wfi_debug_irq_priority": wfi_case(1,0,0,1);
            "wfi_step_nop": wfi_case(0,1,0,0);
            "wfi_wake_stall": begin wfi_case(0,0,1,0); wfi_case(1,0,1,0); wfi_case(1,0,1,1); end
            default: $fatal(1,"unknown case %s", scenario);
        endcase
        $display("PASS: m1a3 legacy debug %s", scenario);
        $finish;
    end

    initial begin
        #1000000;
        $fatal(1, "timeout case=%s halted=%b sleep=%b x_pc=%h dpc=%h", scenario, halted, sleeping, dut.x_pc, dut.dpc_o);
    end
endmodule

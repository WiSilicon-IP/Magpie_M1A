// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// TAP transactions adapted from dv/cpu/regress/legacy/debug_jtag/tb_debug_jtag.v.
`timescale 1ns/1ps
module tb_legacy_debug_jtag;
    bit clk, resetn, tck, tms, tdi;
    wire tdo;
    always #5 clk=~clk;

    localparam [4:0] IR_IDCODE=1, IR_DTMCS=16, IR_DMI=17;
    localparam [1:0] DMI_OP_NOP=0,DMI_OP_READ=1,DMI_OP_WRITE=2;
    localparam [6:0] DMI_DMCONTROL='h10, DMI_DMSTATUS='h11, DMI_ABSTRACTCS='h16,
                     DMI_COMMAND='h17, DMI_DATA0='h04;

    magpie_soc_top #(.ROM_HEX("firmware.hex")) dut (
        .clk(clk), .por_n(resetn), .tck(tck), .tms(tms), .tdi(tdi), .tdo(tdo),
        .uart_rx_i(1'b1), .gpio_i(32'b0), .spi_sck_i(1'b0), .spi_mosi_i(1'b0),
        .spi_miso_i(1'b0), .spi_cs_n_i(1'b1), .i2c_scl_i(1'b1), .i2c_sda_i(1'b1),
        .can_rx_i(1'b1), .ext_safety_req_i(1'b0), .test_mode_i(1'b0));

    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    task tap_step;
        input tms_i;
        input tdi_i;
        output tdo_o;
        begin
            tms = tms_i;
            tdi = tdi_i;
            tck = 1'b0;
            tick();
            tck = 1'b1;
            tick();
            tdo_o = tdo;
            tck = 1'b0;
            tick();
        end
    endtask

    task tap_step_ignore;
        input tms_i;
        input tdi_i;
        reg tdo_unused;
        begin
            tap_step(tms_i, tdi_i, tdo_unused);
        end
    endtask

    task jtag_reset_to_rti;
        integer i;
        begin
            for (i = 0; i < 6; i = i + 1)
                tap_step_ignore(1'b1, 1'b0);
            tap_step_ignore(1'b0, 1'b0);
        end
    endtask

    task jtag_shift_ir;
        input [4:0] ir;
        integer i;
        begin
            tap_step_ignore(1'b1, 1'b0);
            tap_step_ignore(1'b1, 1'b0);
            tap_step_ignore(1'b0, 1'b0);
            tap_step_ignore(1'b0, 1'b0);
            for (i = 0; i < 5; i = i + 1)
                tap_step_ignore((i == 4), ir[i]);
            tap_step_ignore(1'b1, 1'b0);
            tap_step_ignore(1'b0, 1'b0);
        end
    endtask

    task jtag_shift_dr;
        input [40:0] data_in;
        input integer length;
        output [40:0] data_out;
        integer i;
        reg tdo_bit;
        begin
            data_out = 41'd0;
            tap_step_ignore(1'b1, 1'b0);
            tap_step_ignore(1'b0, 1'b0);
            tap_step_ignore(1'b0, 1'b0);
            for (i = 0; i < length; i = i + 1) begin
                tap_step((i == length - 1), data_in[i], tdo_bit);
                data_out[i] = tdo_bit;
            end
            tap_step_ignore(1'b1, 1'b0);
            tap_step_ignore(1'b0, 1'b0);
        end
    endtask

    task jtag_read_idcode;
        output [31:0] idcode;
        reg [40:0] scan_out;
        begin
            jtag_shift_ir(IR_IDCODE);
            jtag_shift_dr(41'd0, 32, scan_out);
            idcode = scan_out[31:0];
        end
    endtask

    task jtag_read_dtmcs;
        output [31:0] dtmcs;
        reg [40:0] scan_out;
        begin
            jtag_shift_ir(IR_DTMCS);
            jtag_shift_dr(41'd0, 32, scan_out);
            dtmcs = scan_out[31:0];
        end
    endtask

    task jtag_dmi_op;
        input [6:0] addr;
        input [31:0] data;
        input [1:0] op;
        output [31:0] out_data;
        output [1:0] out_stat;
        reg [40:0] scan_in;
        reg [40:0] scan_out;
        begin
            jtag_shift_ir(IR_DMI);
            scan_in = {addr, data, op};
            jtag_shift_dr(scan_in, 41, scan_out);
            out_data = scan_out[33:2];
            out_stat = scan_out[1:0];
        end
    endtask

    task jtag_dmi_write;
        input [6:0] addr;
        input [31:0] data;
        reg [31:0] unused_data;
        reg [1:0] unused_stat;
        begin
            jtag_dmi_op(addr, data, DMI_OP_WRITE, unused_data, unused_stat);
        end
    endtask

    task jtag_dmi_read;
        input [6:0] addr;
        output [31:0] data;
        reg [31:0] unused_data;
        reg [1:0] stat;
        begin
            jtag_dmi_op(addr, 32'd0, DMI_OP_READ, unused_data, stat);
            jtag_dmi_op(7'd0, 32'd0, DMI_OP_NOP, data, stat);
            if (stat != 2'd0) begin
                $fatal(1, "JTAG DMI read dmistat=%0d addr=%h", stat, addr);
            end
        end
    endtask

    task jtag_wait_halted;
        integer i;
        reg [31:0] status;
        begin
            for (i = 0; i < 80; i = i + 1) begin
                jtag_dmi_read(DMI_DMSTATUS, status);
                if (status[8])
                    i = 80;
            end
            if (status[10]) begin
                $fatal(1, "JTAG hart did not halt");
            end
        end
    endtask

    task jtag_wait_running;
        integer i;
        reg [31:0] status;
        begin
            for (i = 0; i < 40; i = i + 1) begin
                jtag_dmi_read(DMI_DMSTATUS, status);
                if (status[10])
                    i = 40;
            end
            if (!status[10]) begin
                $fatal(1, "JTAG hart did not resume");
            end
        end
    endtask

    task jtag_abstract_read;
        input [15:0] regno;
        output [31:0] data;
        reg [31:0] abstractcs;
        begin
            jtag_dmi_write(DMI_ABSTRACTCS, 32'h0000_0700);
            jtag_dmi_write(DMI_COMMAND, 32'h0022_0000 | {16'h0, regno});
            jtag_dmi_read(DMI_ABSTRACTCS, abstractcs);
            if (abstractcs[10:8] != 3'd0) begin
                $fatal(1, "JTAG abstract read cmderr regno=%h abstractcs=%h", regno, abstractcs);
            end
            jtag_dmi_read(DMI_DATA0, data);
        end
    endtask


    reg [31:0] value;
    initial begin
        repeat (8) tick();
        resetn=1;
        repeat (60) tick();
        jtag_reset_to_rti();
        jtag_read_idcode(value);
        if (value !== 32'h10a98ad3) $fatal(1,"IDCODE=%h",value);
        jtag_read_dtmcs(value);
        if (value[9:0] !== 10'h071) $fatal(1,"DTMCS=%h",value);
        jtag_dmi_write(DMI_DMCONTROL, 1);
        jtag_dmi_write(DMI_DMCONTROL, 'h80000001);
        jtag_wait_halted();
        jtag_abstract_read('h1001, value);
        if (value !== 'h123) $fatal(1,"x1=%h",value);
        jtag_abstract_read('h7b1, value);
        if (value !== 12) $fatal(1,"dpc=%h",value);
        jtag_dmi_write(DMI_DATA0, 'h456);
        jtag_dmi_write(DMI_COMMAND, 'h00231001);
        jtag_dmi_read(DMI_ABSTRACTCS, value);
        if (value[10:8] !== 0) $fatal(1,"abstract write status=%h",value);
        jtag_dmi_write(DMI_DMCONTROL, 'h40000001);
        jtag_dmi_write(DMI_DMCONTROL, 1);
        jtag_wait_running();
        jtag_dmi_write(DMI_COMMAND, 'h00221001);
        jtag_dmi_read(DMI_ABSTRACTCS, value);
        if (value[10:8] !== 3'd4) $fatal(1,"running abstract status=%h",value);
        jtag_dmi_write(DMI_ABSTRACTCS, 'h700);
        jtag_dmi_write(DMI_DMCONTROL, 'h80000001);
        jtag_wait_halted();
        jtag_abstract_read('h1001, value);
        if (value !== 'h456) $fatal(1,"written x1=%h",value);
        $display("PASS: m1a3 legacy debug debug_jtag");
        $finish;
    end
    initial begin #1000000; $fatal(1,"JTAG watchdog"); end
endmodule

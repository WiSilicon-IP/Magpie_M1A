// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// magpie_soc_top.v -- Magpie_M1A v2 reference SoC
// -----------------------------------------------------------------------------
//   cpu_m1_top (RV32IMC+Zb*+Zicond, frozen M1A core)
//     -> axil_bridge (native valid/ready -> AXI4-Lite, M1A proven)
//     -> AXI4 tie-off (len 0, INCR, size 2)  m0 = I-side, m1 = D-side
//   axi_xbar 3M x 5S   (I-side reaches ROM + SRAM only)
//     s0 Boot ROM  0x0000_0000  16 KB   soc_mem (READ_ONLY)
//     s1 SRAM      0x2000_0000 128 KB   soc_mem
//     s2 CLINT     0x0200_0000  64 KB   clint   (M1A)
//     s3 PLIC      0x0C00_0000  64 MB   soc_plic (level gateways, 15 sources)
//     s4 APB       0x1000_0000  64 KB   axi2apb, 4 KB slots:
//        0 UART  1 I2C  2 SPI  3 GPIO  4 TIMER  5 WDT  6 CAN  7 SYSCTL
//   PLIC sources: 1 UART 2 I2C 3 SPI 4 GPIO 5 TIMER 6 WDT 7 CAN 8 BUS-ERROR
//   JTAG -> dtm (DTM + DM, M1A); ndmreset and WDT reset go through soc_rstgen.
//   Bus errors (AXI SLVERR/DECERR) are recorded in SYSCTL and raise PLIC
//   source 8: the frozen M1A core has no bus-error input (imprecise reporting).
// =============================================================================
module magpie_soc_top #(
    parameter [31:0] RESET_PC   = 32'h0000_0000,
    parameter        ROM_HEX    = "",
    parameter        SRAM_HEX   = "",
    parameter integer ROM_WORDS  = 4096,     // 16 KB
    parameter integer SRAM_WORDS = 32768,    // 128 KB
    parameter integer MEM_READ_LATENCY = 0,  // 1 when u_rom/u_sram are soc_mem_t28 (sync-read macros)
    parameter        RV32A       = 0,
    parameter        PMP_ENTRIES = 0,
    parameter PMP_GRANULARITY = 0,
    // Dual-core lockstep. 0 = original single core (default; no extra logic is built).
    // 1 = add the shadow core + comparator (cpu_m1_lockstep) beside u_cpu.
    parameter        LOCKSTEP        = 0,
    parameter integer LOCKSTEP_OFFSET = 2,
    parameter        LOCKSTEP_SHADOW_BP = 0,
    // SEC-DED (39,32) ECC on ROM and SRAM (needs MEM_READ_LATENCY = 1). 0 = no ECC (default).
    parameter        MEM_ECC = 0
) (
    input  wire        clk,
    input  wire        por_n,
    // JTAG
    input  wire        tck,
    input  wire        tms,
    input  wire        tdi,
    output wire        tdo,
    // UART
    output wire        uart_tx_o,
    input  wire        uart_rx_i,
    // GPIO
    input  wire [31:0] gpio_i,
    output wire [31:0] gpio_o,
    output wire [31:0] gpio_oe,
    // SPI (master or slave; pad enables for bidirectional pins)
    output wire        spi_sck_o,
    output wire        spi_sck_oe,
    input  wire        spi_sck_i,
    output wire        spi_mosi_o,
    output wire        spi_mosi_oe,
    input  wire        spi_mosi_i,
    output wire        spi_miso_o,
    output wire        spi_miso_oe,
    input  wire        spi_miso_i,
    output wire [3:0]  spi_cs_n_o,
    output wire        spi_cs_n_oe,
    input  wire        spi_cs_n_i,
    // I2C (open drain: *_oe = 1 drives low)
    output wire        i2c_scl_o,
    output wire        i2c_scl_oe,
    input  wire        i2c_scl_i,
    output wire        i2c_sda_o,
    output wire        i2c_sda_oe,
    input  wire        i2c_sda_i,
    // CAN
    output wire        can_tx_o,
    input  wire        can_rx_i,
    // status / debug
    output wire        trap,
    output wire        cpu_clk_en,
    output wire [2:0]  rst_cause,
    output wire [31:0] dbg_pc,
    output wire [31:0] dbg_instr,
    // safety error, dual rail: 2'b01 = no error (lockstep mismatch or uncorrectable
    // memory error; stays 2'b01 when LOCKSTEP = 0 and MEM_ECC = 0). Sticky until
    // firmware clears SAFETY_STAT; survives the system reset the error causes.
    output wire [1:0]  safety_err_o
);
    localparam integer NM = 3, NS = 5, IDW = 4, SIDW = 6, NSLV = 8;

    // ------------------------------------------------------------------ reset
    wire sys_rst_n, por_rst_n, wdt_rst, ndmreset, sb_busy;
    wire [3:0] rst_cause_clr, rst_cause_full;
    wire [1:0] safety_flags, safety_flags_clr;
    wire [1:0] lockstep_err;               // dual rail from the checker (2'b01 = ok)
    wire       lockstep_cmp_en, lockstep_selftest, lockstep_err_clr, major_rst_en;
    wire       mem_ce, mem_ue, mem_err_sram;
    wire [31:0] mem_err_addr;
    wire [1:0] ecc_inject;
    wire       lockstep_bad = (lockstep_err != 2'b01);
    wire [1:0] safety_evt   = {mem_ue, lockstep_bad};
    assign rst_cause = rst_cause_full[2:0];
    // Preserve a watchdog pulse until an active SBA bus transaction drains.
    reg wdt_pending;
    always @(posedge clk or negedge por_rst_n) begin
        if (!por_rst_n) wdt_pending <= 1'b0;
        else wdt_pending <= (wdt_pending || wdt_rst) && sb_busy;
    end
    soc_rstgen u_rstgen (
        .clk(clk), .por_n(por_n), .wdt_req((wdt_rst || wdt_pending) && !sb_busy), .dbg_req(ndmreset && !sb_busy),
        .safety_req((|safety_evt) && major_rst_en), .safety_evt(safety_evt),
        .cause_clr(rst_cause_clr), .safety_clr(safety_flags_clr),
        .sys_rst_n(sys_rst_n), .por_rst_n_o(por_rst_n),
        .rst_cause(rst_cause_full), .safety_flags(safety_flags), .safety_err_o(safety_err_o)
    );

    // ------------------------------------------------------------------ core
    wire        ibus_req, ibus_ready, dbus_req, dbus_we, dbus_ready;
    wire [31:0] ibus_addr, ibus_rdata, dbus_addr, dbus_wdata, dbus_rdata;
    wire [3:0]  dbus_wstrb;
    wire        mtip, msip, meip;          // from CLINT / PLIC (combinational)
    // Interrupt lines are registered before the core: the core has a combinational
    // path irq -> csr.irq_pending -> redirect_target -> i_mem_addr (phys line report);
    // a flop here cuts mtime>=mtimecmp compare and the PLIC priority encoder off that
    // path at the cost of one cycle of interrupt latency.
    reg         mtip_q, msip_q, meip_q;
    always @(posedge clk or negedge sys_rst_n) begin
        if (!sys_rst_n) begin
            mtip_q <= 1'b0; msip_q <= 1'b0; meip_q <= 1'b0;
        end else begin
            mtip_q <= mtip; msip_q <= msip; meip_q <= meip;
        end
    end
    wire        dm_halt_req, dm_resume_req, hart_halted, debug_mode;
    wire        dm_acc_en, dm_acc_write, dm_acc_err;
    wire [15:0] dm_acc_regno;
    wire [31:0] dm_acc_wdata, dm_acc_rdata;
    wire [2:0]  dbg_state_unused;

    wire core_wfi, wfi_cg_en, cpu_clk;
    wire        bp_pred_taken;
    wire [31:0] bp_pred_target;
    assign cpu_clk_en = !(core_wfi && wfi_cg_en);
    soc_icg u_cpu_icg (.clk_i(clk), .en_i(cpu_clk_en), .clk_o(cpu_clk));

    cpu_m1_top #(.RESET_PC(RESET_PC), .RV32A(RV32A), .PMP_ENTRIES(PMP_ENTRIES), .PMP_GRANULARITY(PMP_GRANULARITY)) u_cpu (
        .reset_pc(RESET_PC),
        .clk(cpu_clk), .resetn(sys_rst_n), .trap(trap), .core_wfi(core_wfi),
        .ibus_req(ibus_req), .ibus_addr(ibus_addr), .ibus_ready(ibus_ready), .ibus_rdata(ibus_rdata),
        .dbus_req(dbus_req), .dbus_addr(dbus_addr), .dbus_we(dbus_we), .dbus_wstrb(dbus_wstrb),
        .dbus_wdata(dbus_wdata), .dbus_ready(dbus_ready), .dbus_rdata(dbus_rdata),
        .irq_external_pulse(1'b0), .mtip(mtip_q), .msip(msip_q), .meip(meip_q),
        .dm_halt_req(dm_halt_req), .dm_resume_req(dm_resume_req),
        .dm_hart_halted(hart_halted), .debug_mode(debug_mode),
        .dm_acc_en(dm_acc_en), .dm_acc_write(dm_acc_write), .dm_acc_regno(dm_acc_regno),
        .dm_acc_wdata(dm_acc_wdata), .dm_acc_rdata(dm_acc_rdata), .dm_acc_err(dm_acc_err),
        .dbg_pc(dbg_pc), .dbg_instr(dbg_instr), .dbg_state(dbg_state_unused),
        .bp_pred_taken_o(bp_pred_taken), .bp_pred_target_o(bp_pred_target),
        .bp_ext_taken_i(1'b0), .bp_ext_target_i(32'h0)
    );

    // ---------------------------------------------------------------- lockstep
    // The main core above is identical in both configurations; the checker only
    // observes its pins.
    generate
    if (LOCKSTEP != 0) begin : g_lockstep
        wire shadow_clk, shadow_clk_en;
        wire lockstep_err_pulse_unused;
        soc_icg u_shadow_icg (.clk_i(clk), .en_i(shadow_clk_en), .clk_o(shadow_clk));
        cpu_m1_lockstep #(
            .RESET_PC(RESET_PC), .RV32A(RV32A), .PMP_ENTRIES(PMP_ENTRIES),
            .PMP_GRANULARITY(PMP_GRANULARITY),
            .OFFSET(LOCKSTEP_OFFSET), .SHADOW_BP(LOCKSTEP_SHADOW_BP)
        ) u_lockstep (
            .clk_i(clk), .shadow_clk_i(shadow_clk), .shadow_clk_en_o(shadow_clk_en),
            .resetn_i(sys_rst_n), .reset_pc_i(RESET_PC), .main_clk_en_i(cpu_clk_en),
            .ibus_ready_i(ibus_ready), .ibus_rdata_i(ibus_rdata),
            .dbus_ready_i(dbus_ready), .dbus_rdata_i(dbus_rdata),
            .irq_external_pulse_i(1'b0), .mtip_i(mtip_q), .msip_i(msip_q), .meip_i(meip_q),
            .dm_halt_req_i(dm_halt_req), .dm_resume_req_i(dm_resume_req),
            .dm_acc_en_i(dm_acc_en), .dm_acc_write_i(dm_acc_write),
            .dm_acc_regno_i(dm_acc_regno), .dm_acc_wdata_i(dm_acc_wdata),
            .bp_pred_taken_i(bp_pred_taken), .bp_pred_target_i(bp_pred_target),
            .trap_i(trap), .core_wfi_i(core_wfi),
            .ibus_req_i(ibus_req), .ibus_addr_i(ibus_addr),
            .dbus_req_i(dbus_req), .dbus_addr_i(dbus_addr), .dbus_we_i(dbus_we),
            .dbus_wstrb_i(dbus_wstrb), .dbus_wdata_i(dbus_wdata),
            .dm_hart_halted_i(hart_halted), .debug_mode_i(debug_mode),
            .dm_acc_rdata_i(dm_acc_rdata), .dm_acc_err_i(dm_acc_err),
            .dbg_pc_i(dbg_pc), .dbg_instr_i(dbg_instr), .dbg_state_i(dbg_state_unused),
            // test_mode_i: to be driven by the scan test-mode pin when DFT is inserted
            .test_mode_i(1'b0), .selftest_i(lockstep_selftest), .err_clr_i(lockstep_err_clr),
            .cmp_en_o(lockstep_cmp_en), .err_o(lockstep_err),
            .err_pulse_o(lockstep_err_pulse_unused)
        );
    end else begin : g_single
        assign lockstep_err    = 2'b01;
        assign lockstep_cmp_en = 1'b0;
    end
    endgenerate

    // ------------------------------------------------------------------ debug
    wire [31:0] sb_awaddr, sb_araddr, sb_wdata, sb_rdata;
    wire [3:0] sb_wstrb;
    wire [1:0] sb_bresp, sb_rresp;
    wire sb_awvalid, sb_awready, sb_wvalid, sb_wready, sb_bvalid, sb_bready;
    wire sb_arvalid, sb_arready, sb_rvalid, sb_rready;
    wire [63:0] dmi_reads_unused, dmi_writes_unused;
    dtm u_dtm (
        .clk(clk), .rst(!por_rst_n), .sys_rst_n(sys_rst_n),
        .tck(tck), .tms(tms), .tdi(tdi), .tdo(tdo),
        .halt_req(dm_halt_req), .resume_req(dm_resume_req), .ndmreset(ndmreset),
        .hart_halted(hart_halted), .hart_havereset(1'b0),
        .acc_en(dm_acc_en), .acc_write(dm_acc_write), .acc_regno(dm_acc_regno),
        .acc_wdata(dm_acc_wdata), .acc_rdata(dm_acc_rdata), .acc_err(dm_acc_err),
        .sba_awaddr(sb_awaddr), .sba_awvalid(sb_awvalid), .sba_awready(sb_awready),
        .sba_wdata(sb_wdata), .sba_wstrb(sb_wstrb), .sba_wvalid(sb_wvalid), .sba_wready(sb_wready),
        .sba_bresp(sb_bresp), .sba_bvalid(sb_bvalid), .sba_bready(sb_bready),
        .sba_araddr(sb_araddr), .sba_arvalid(sb_arvalid), .sba_arready(sb_arready),
        .sba_rdata(sb_rdata), .sba_rresp(sb_rresp), .sba_rvalid(sb_rvalid), .sba_rready(sb_rready),
        .sba_busy(sb_busy),
        .dmi_reads(dmi_reads_unused), .dmi_writes(dmi_writes_unused)
    );

    // ------------------------------------------------- native -> AXI4-Lite
    wire        i_arvalid, i_arready, i_rvalid, i_rready;
    wire [31:0] i_araddr, i_rdata;
    wire [2:0]  i_arprot;
    wire [1:0]  i_rresp;
    wire        d_arvalid, d_arready, d_rvalid, d_rready;
    wire        d_awvalid, d_awready, d_wvalid, d_wready, d_bvalid, d_bready;
    wire [31:0] d_araddr, d_rdata, d_awaddr, d_wdata;
    wire [2:0]  d_arprot, d_awprot;
    wire [1:0]  d_rresp, d_bresp;
    wire [3:0]  d_wstrb;
    wire        axi_err_unused;

    axil_bridge u_axil (
        .clk(clk), .resetn(sys_rst_n),
        .ibus_req(ibus_req), .ibus_addr(ibus_addr), .ibus_ready(ibus_ready), .ibus_rdata(ibus_rdata),
        .dbus_req(dbus_req), .dbus_addr(dbus_addr), .dbus_we(dbus_we), .dbus_wstrb(dbus_wstrb),
        .dbus_wdata(dbus_wdata), .dbus_ready(dbus_ready), .dbus_rdata(dbus_rdata),
        .m_axi_i_arvalid(i_arvalid), .m_axi_i_arready(i_arready), .m_axi_i_araddr(i_araddr),
        .m_axi_i_arprot(i_arprot), .m_axi_i_rvalid(i_rvalid), .m_axi_i_rready(i_rready),
        .m_axi_i_rdata(i_rdata), .m_axi_i_rresp(i_rresp),
        .m_axi_d_arvalid(d_arvalid), .m_axi_d_arready(d_arready), .m_axi_d_araddr(d_araddr),
        .m_axi_d_arprot(d_arprot), .m_axi_d_rvalid(d_rvalid), .m_axi_d_rready(d_rready),
        .m_axi_d_rdata(d_rdata), .m_axi_d_rresp(d_rresp),
        .m_axi_d_awvalid(d_awvalid), .m_axi_d_awready(d_awready), .m_axi_d_awaddr(d_awaddr),
        .m_axi_d_awprot(d_awprot), .m_axi_d_wvalid(d_wvalid), .m_axi_d_wready(d_wready),
        .m_axi_d_wdata(d_wdata), .m_axi_d_wstrb(d_wstrb),
        .m_axi_d_bvalid(d_bvalid), .m_axi_d_bready(d_bready), .m_axi_d_bresp(d_bresp),
        .dbg_axi_err(axi_err_unused)
    );

    // ------------------------------------------------------------- crossbar
    // master side (packed m2 = SBA, m1 = D, m0 = I). AXI4 tie-offs for AXI4-Lite masters.
    wire [NM-1:0]      x_awready, x_wready, x_bvalid, x_arready, x_rvalid, x_rlast;
    wire [NM*IDW-1:0]  x_bid, x_rid;
    wire [NM*2-1:0]    x_bresp, x_rresp;
    wire [NM*32-1:0]   x_rdata;

    assign i_arready = x_arready[0];
    assign i_rvalid  = x_rvalid[0];
    assign i_rdata   = x_rdata[31:0];
    assign i_rresp   = x_rresp[1:0];
    assign d_arready = x_arready[1];
    assign d_rvalid  = x_rvalid[1];
    assign d_rdata   = x_rdata[63:32];
    assign d_rresp   = x_rresp[3:2];
    assign d_awready = x_awready[1];
    assign d_wready  = x_wready[1];
    assign d_bvalid  = x_bvalid[1];
    assign d_bresp   = x_bresp[3:2];

    // Once admitted, hold each SBA address channel until accepted. CPU
    // requests win when a new SBA request competes for the same channel.
    reg sb_ar_admitted, sb_wr_admitted, sb_aw_accepted, sb_w_accepted;
    wire cpu_bus_request = i_arvalid || d_arvalid || d_awvalid || d_wvalid;
    wire sb_ar_allow = sb_ar_admitted || !cpu_bus_request;
    wire sb_wr_allow = sb_wr_admitted || !cpu_bus_request;
    always @(posedge clk or negedge sys_rst_n) begin
        if (!sys_rst_n) begin
            sb_ar_admitted <= 0; sb_wr_admitted <= 0;
            sb_aw_accepted <= 0; sb_w_accepted <= 0;
        end else begin
            if (sb_arvalid && sb_ar_allow)
                sb_ar_admitted <= !x_arready[2];
            if ((sb_awvalid || sb_wvalid) && sb_wr_allow) begin
                sb_wr_admitted <= 1;
                if (sb_awvalid && x_awready[2]) sb_aw_accepted <= 1;
                if (sb_wvalid && x_wready[2]) sb_w_accepted <= 1;
                if ((sb_aw_accepted || (sb_awvalid && x_awready[2])) &&
                    (sb_w_accepted || (sb_wvalid && x_wready[2]))) begin
                    sb_wr_admitted <= 0; sb_aw_accepted <= 0; sb_w_accepted <= 0;
                end
            end
        end
    end

    assign sb_awready = x_awready[2] && sb_wr_allow;
    assign sb_wready = x_wready[2] && sb_wr_allow;
    assign sb_bvalid = x_bvalid[2];
    assign sb_bresp = x_bresp[5:4];
    assign sb_arready = x_arready[2] && sb_ar_allow;
    assign sb_rvalid = x_rvalid[2];
    assign sb_rdata = x_rdata[95:64];
    assign sb_rresp = x_rresp[5:4];

    // slave side
    wire [NS*SIDW-1:0] s_awid, s_bid, s_arid, s_rid;
    wire [NS*32-1:0]   s_awaddr, s_araddr, s_wdata, s_rdata;
    wire [NS*8-1:0]    s_awlen, s_arlen;
    wire [NS*3-1:0]    s_awsize, s_arsize, s_awprot, s_arprot;
    wire [NS*2-1:0]    s_awburst, s_arburst, s_bresp, s_rresp;
    wire [NS-1:0]      s_awlock, s_arlock;
    wire [NS*4-1:0]    s_awcache, s_arcache, s_wstrb;
    wire [NS-1:0]      s_awvalid, s_awready, s_wlast, s_wvalid, s_wready;
    wire [NS-1:0]      s_bvalid, s_bready, s_arvalid, s_arready, s_rlast, s_rvalid, s_rready;

    axi_xbar #(
        .NM(NM), .NS(NS), .IDW(IDW),
        .CONN({5'b11111, 5'b11111, 5'b00011})
    ) u_xbar (
        .clk(clk), .rst_n(sys_rst_n),
        .s_axi_awid    ({3*IDW{1'b0}}),
        .s_axi_awaddr  ({ sb_awaddr, d_awaddr, 32'h0 }),
        .s_axi_awlen   ({ 8'd0, 8'd0, 8'd0 }),
        .s_axi_awsize  ({ 3'd2, 3'd2, 3'd2 }),
        .s_axi_awburst ({ 2'b01, 2'b01, 2'b01 }),
        .s_axi_awlock  ( 3'b000 ),
        .s_axi_awcache ({ 4'b0010, 4'b0010, 4'b0010 }),
        .s_axi_awprot  ({ 3'b000, d_awprot, 3'b000 }),
        .s_axi_awvalid ({ sb_awvalid && sb_wr_allow, d_awvalid, 1'b0 }),
        .s_axi_awready ( x_awready ),
        .s_axi_wdata   ({ sb_wdata, d_wdata, 32'h0 }),
        .s_axi_wstrb   ({ sb_wstrb, d_wstrb, 4'h0 }),
        .s_axi_wlast   ( 3'b111 ),
        .s_axi_wvalid  ({ sb_wvalid && sb_wr_allow, d_wvalid, 1'b0 }),
        .s_axi_wready  ( x_wready ),
        .s_axi_bid     ( x_bid ),
        .s_axi_bresp   ( x_bresp ),
        .s_axi_bvalid  ( x_bvalid ),
        .s_axi_bready  ({ sb_bready, d_bready, 1'b1 }),
        .s_axi_arid    ({3*IDW{1'b0}}),
        .s_axi_araddr  ({ sb_araddr, d_araddr, i_araddr }),
        .s_axi_arlen   ({ 8'd0, 8'd0, 8'd0 }),
        .s_axi_arsize  ({ 3'd2, 3'd2, 3'd2 }),
        .s_axi_arburst ({ 2'b01, 2'b01, 2'b01 }),
        .s_axi_arlock  ( 3'b000 ),
        .s_axi_arcache ({ 4'b0010, 4'b0010, 4'b0010 }),
        .s_axi_arprot  ({ 3'b000, d_arprot, i_arprot }),
        .s_axi_arvalid ({ sb_arvalid && sb_ar_allow, d_arvalid, i_arvalid }),
        .s_axi_arready ( x_arready ),
        .s_axi_rid     ( x_rid ),
        .s_axi_rdata   ( x_rdata ),
        .s_axi_rresp   ( x_rresp ),
        .s_axi_rlast   ( x_rlast ),
        .s_axi_rvalid  ( x_rvalid ),
        .s_axi_rready  ({ sb_rready, d_rready, i_rready }),
        .m_axi_awid(s_awid), .m_axi_awaddr(s_awaddr), .m_axi_awlen(s_awlen), .m_axi_awsize(s_awsize),
        .m_axi_awburst(s_awburst), .m_axi_awlock(s_awlock), .m_axi_awcache(s_awcache),
        .m_axi_awprot(s_awprot), .m_axi_awvalid(s_awvalid), .m_axi_awready(s_awready),
        .m_axi_wdata(s_wdata), .m_axi_wstrb(s_wstrb), .m_axi_wlast(s_wlast),
        .m_axi_wvalid(s_wvalid), .m_axi_wready(s_wready),
        .m_axi_bid(s_bid), .m_axi_bresp(s_bresp), .m_axi_bvalid(s_bvalid), .m_axi_bready(s_bready),
        .m_axi_arid(s_arid), .m_axi_araddr(s_araddr), .m_axi_arlen(s_arlen), .m_axi_arsize(s_arsize),
        .m_axi_arburst(s_arburst), .m_axi_arlock(s_arlock), .m_axi_arcache(s_arcache),
        .m_axi_arprot(s_arprot), .m_axi_arvalid(s_arvalid), .m_axi_arready(s_arready),
        .m_axi_rid(s_rid), .m_axi_rdata(s_rdata), .m_axi_rresp(s_rresp), .m_axi_rlast(s_rlast),
        .m_axi_rvalid(s_rvalid), .m_axi_rready(s_rready)
    );

    // ---------------------------------------- s0..s3: AXI4 -> register bus
    wire [3:0]  r_en, r_err, r_busy, r_rhold, r_rerr;
    wire [31:0] r_addr  [0:3];
    wire [3:0]  r_wstrb [0:3];
    wire [31:0] r_wdata [0:3];
    wire [31:0] r_rdata [0:3];

    genvar gs;
    generate for (gs = 0; gs < 4; gs = gs + 1) begin : g_regslv
        axi4_to_reg #(.IDW(SIDW), .READ_LATENCY((gs < 2) ? MEM_READ_LATENCY : 0)) u_a2r (
            .clk(clk), .rst_n(sys_rst_n),
            .s_axi_awid(s_awid[gs*SIDW +: SIDW]), .s_axi_awaddr(s_awaddr[gs*32 +: 32]),
            .s_axi_awlen(s_awlen[gs*8 +: 8]), .s_axi_awsize(s_awsize[gs*3 +: 3]), .s_axi_awburst(s_awburst[gs*2 +: 2]),
            .s_axi_awvalid(s_awvalid[gs]), .s_axi_awready(s_awready[gs]),
            .s_axi_wdata(s_wdata[gs*32 +: 32]), .s_axi_wstrb(s_wstrb[gs*4 +: 4]),
            .s_axi_wlast(s_wlast[gs]), .s_axi_wvalid(s_wvalid[gs]), .s_axi_wready(s_wready[gs]),
            .s_axi_bid(s_bid[gs*SIDW +: SIDW]), .s_axi_bresp(s_bresp[gs*2 +: 2]),
            .s_axi_bvalid(s_bvalid[gs]), .s_axi_bready(s_bready[gs]),
            .s_axi_arid(s_arid[gs*SIDW +: SIDW]), .s_axi_araddr(s_araddr[gs*32 +: 32]),
            .s_axi_arlen(s_arlen[gs*8 +: 8]), .s_axi_arsize(s_arsize[gs*3 +: 3]), .s_axi_arburst(s_arburst[gs*2 +: 2]),
            .s_axi_arvalid(s_arvalid[gs]), .s_axi_arready(s_arready[gs]),
            .s_axi_rid(s_rid[gs*SIDW +: SIDW]), .s_axi_rdata(s_rdata[gs*32 +: 32]),
            .s_axi_rresp(s_rresp[gs*2 +: 2]), .s_axi_rlast(s_rlast[gs]),
            .s_axi_rvalid(s_rvalid[gs]), .s_axi_rready(s_rready[gs]),
            .reg_en(r_en[gs]), .reg_addr(r_addr[gs]), .reg_wstrb(r_wstrb[gs]),
            .reg_wdata(r_wdata[gs]), .reg_rdata(r_rdata[gs]), .reg_err(r_err[gs]),
            .reg_busy(r_busy[gs]), .reg_rhold(r_rhold[gs]), .reg_rerr(r_rerr[gs])
        );
    end endgenerate

    // ROM / SRAM implementation, selected by MEM_READ_LATENCY:
    //   0 -> soc_mem      (behavioural, combinational read)      hierarchy g_bmem.u_rom / u_sram
    //   1 -> soc_mem_t28  (28 nm sync-read macros or models,      hierarchy g_tmem.u_rom / u_sram
    //                      4 x 8192x32 SRAM banks, 1 x 4096x32 ROM; ip/sys/soc_mem)
    generate if (MEM_READ_LATENCY == 0) begin : g_bmem
        soc_mem #(.WORDS(ROM_WORDS), .READ_ONLY(1), .INIT_HEX(ROM_HEX)) u_rom (
            .clk(clk), .en(r_en[0]), .addr(r_addr[0]), .wstrb(r_wstrb[0]), .wdata(r_wdata[0]),
            .rdata(r_rdata[0]), .err(r_err[0])
        );
        soc_mem #(.WORDS(SRAM_WORDS), .READ_ONLY(0), .INIT_HEX(SRAM_HEX)) u_sram (
            .clk(clk), .en(r_en[1]), .addr(r_addr[1]), .wstrb(r_wstrb[1]), .wdata(r_wdata[1]),
            .rdata(r_rdata[1]), .err(r_err[1])
        );
    end else if (MEM_ECC == 0) begin : g_tmem
        soc_mem_t28 #(.WORDS(ROM_WORDS), .BANK_WORDS(ROM_WORDS), .READ_ONLY(1), .INIT_HEX(ROM_HEX)) u_rom (
            .clk(clk), .en(r_en[0]), .addr(r_addr[0]), .wstrb(r_wstrb[0]), .wdata(r_wdata[0]),
            .rdata(r_rdata[0]), .err(r_err[0])
        );
        soc_mem_t28 #(.WORDS(SRAM_WORDS), .BANK_WORDS(8192), .READ_ONLY(0), .INIT_HEX(SRAM_HEX)) u_sram (
            .clk(clk), .en(r_en[1]), .addr(r_addr[1]), .wstrb(r_wstrb[1]), .wdata(r_wdata[1]),
            .rdata(r_rdata[1]), .err(r_err[1])
        );
    end else begin : g_tmem
        // same hierarchy names as the non-ECC build: g_tmem.u_rom / g_tmem.u_sram
        wire        rom_ce, rom_ue, ram_ce, ram_ue;
        wire [31:0] rom_eaddr, ram_eaddr;
        soc_mem_ecc #(.WORDS(ROM_WORDS), .BANK_WORDS(ROM_WORDS), .READ_ONLY(1), .INIT_HEX(ROM_HEX)) u_rom (
            .clk(clk), .rst_n(sys_rst_n), .en(r_en[0]), .addr(r_addr[0]), .wstrb(r_wstrb[0]), .wdata(r_wdata[0]),
            .rdata(r_rdata[0]), .err(r_err[0]), .busy(r_busy[0]), .rhold(r_rhold[0]), .rerr(r_rerr[0]),
            .inject_i(2'b00), .ecc_ce_o(rom_ce), .ecc_ue_o(rom_ue), .ecc_addr_o(rom_eaddr)
        );
        soc_mem_ecc #(.WORDS(SRAM_WORDS), .BANK_WORDS(8192), .READ_ONLY(0), .INIT_HEX(SRAM_HEX)) u_sram (
            .clk(clk), .rst_n(sys_rst_n), .en(r_en[1]), .addr(r_addr[1]), .wstrb(r_wstrb[1]), .wdata(r_wdata[1]),
            .rdata(r_rdata[1]), .err(r_err[1]), .busy(r_busy[1]), .rhold(r_rhold[1]), .rerr(r_rerr[1]),
            .inject_i(ecc_inject), .ecc_ce_o(ram_ce), .ecc_ue_o(ram_ue), .ecc_addr_o(ram_eaddr)
        );
        assign mem_ce       = rom_ce | ram_ce;
        assign mem_ue       = rom_ue | ram_ue;
        assign mem_err_sram = ram_ce | ram_ue;
        assign mem_err_addr = (ram_ce | ram_ue) ? ram_eaddr : rom_eaddr;
    end endgenerate
    generate if (MEM_READ_LATENCY == 0 || MEM_ECC == 0) begin : g_noecc
        assign r_busy[1:0]  = 2'b00;
        assign r_rhold[1:0] = 2'b00;
        assign r_rerr[1:0]  = 2'b00;
        assign mem_ce = 1'b0;
        assign mem_ue = 1'b0;
        assign mem_err_sram = 1'b0;
        assign mem_err_addr = 32'h0;
    end endgenerate
    assign r_busy[3:2]  = 2'b00;
    assign r_rhold[3:2] = 2'b00;
    assign r_rerr[3:2]  = 2'b00;
    // synthesis translate_off
    initial if (MEM_ECC != 0 && MEM_READ_LATENCY == 0) $fatal(1, "magpie_soc_top: MEM_ECC needs MEM_READ_LATENCY=1");
    // synthesis translate_on
    clint u_clint (
        .clk(clk), .resetn(sys_rst_n), .en(r_en[2]), .addr(r_addr[2]), .wstrb(r_wstrb[2]),
        .wdata(r_wdata[2]), .rdata(r_rdata[2]), .mtip(mtip), .msip(msip)
    );
    assign r_err[2] = 1'b0;

    wire [15:1] irq_src;   // PLIC source id = bit index
    soc_plic #(.NSRC(15)) u_plic (
        .clk(clk), .rst_n(sys_rst_n), .src(irq_src), .en(r_en[3]), .addr(r_addr[3]),
        .wdata(r_wdata[3]), .wstrb(r_wstrb[3]), .rdata(r_rdata[3]), .meip_o(meip)
    );
    assign r_err[3] = 1'b0;

    // ------------------------------------------- bus-error monitor (to SYSCTL)
    // Address of the in-flight access per channel (core is single outstanding
    // per channel), latched at the address handshake; an error response then
    // reports that address.
    reg [31:0] i_addr_q, d_raddr_q, d_waddr_q;
    always @(posedge clk or negedge sys_rst_n) begin
        if (!sys_rst_n) begin
            i_addr_q <= 32'h0; d_raddr_q <= 32'h0; d_waddr_q <= 32'h0;
        end else begin
            if (i_arvalid && i_arready) i_addr_q  <= i_araddr;
            if (d_arvalid && d_arready) d_raddr_q <= d_araddr;
            if (d_awvalid && d_awready) d_waddr_q <= d_awaddr;
        end
    end
    wire ierr = i_rvalid && i_rready && i_rresp[1];
    wire rerr = d_rvalid && d_rready && d_rresp[1];
    wire berr = d_bvalid && d_bready && d_bresp[1];
    // Simultaneous errors: retain write, then data read, then fetch.
    wire        berr_evt   = ierr | rerr | berr;
    wire        berr_multi = (ierr & rerr) | (ierr & berr) | (rerr & berr);
    wire [31:0] berr_addr  = berr ? d_waddr_q : rerr ? d_raddr_q : i_addr_q;
    wire [1:0]  berr_resp  = berr ? d_bresp   : rerr ? d_rresp   : i_rresp;

    // ------------------------------------------------------- s4: AXI -> APB
    wire [31:0]       paddr, pwdata;
    wire [NSLV-1:0]   psel;
    wire              penable, pwrite;
    wire [3:0]        pstrb;
    wire [2:0]        pprot;
    wire [NSLV*32-1:0] prdata;
    wire [NSLV-1:0]   pready, pslverr;

    axi2apb #(.IDW(SIDW), .NSLV(NSLV)) u_apb (
        .clk(clk), .rst_n(sys_rst_n), .pclken(1'b1),
        .s_axi_awid(s_awid[4*SIDW +: SIDW]), .s_axi_awaddr(s_awaddr[4*32 +: 32]),
        .s_axi_awlen(s_awlen[4*8 +: 8]), .s_axi_awsize(s_awsize[4*3 +: 3]),
        .s_axi_awburst(s_awburst[4*2 +: 2]), .s_axi_awprot(s_awprot[4*3 +: 3]),
        .s_axi_awvalid(s_awvalid[4]), .s_axi_awready(s_awready[4]),
        .s_axi_wdata(s_wdata[4*32 +: 32]), .s_axi_wstrb(s_wstrb[4*4 +: 4]),
        .s_axi_wlast(s_wlast[4]), .s_axi_wvalid(s_wvalid[4]), .s_axi_wready(s_wready[4]),
        .s_axi_bid(s_bid[4*SIDW +: SIDW]), .s_axi_bresp(s_bresp[4*2 +: 2]),
        .s_axi_bvalid(s_bvalid[4]), .s_axi_bready(s_bready[4]),
        .s_axi_arid(s_arid[4*SIDW +: SIDW]), .s_axi_araddr(s_araddr[4*32 +: 32]),
        .s_axi_arlen(s_arlen[4*8 +: 8]), .s_axi_arsize(s_arsize[4*3 +: 3]),
        .s_axi_arburst(s_arburst[4*2 +: 2]), .s_axi_arprot(s_arprot[4*3 +: 3]),
        .s_axi_arvalid(s_arvalid[4]), .s_axi_arready(s_arready[4]),
        .s_axi_rid(s_rid[4*SIDW +: SIDW]), .s_axi_rdata(s_rdata[4*32 +: 32]),
        .s_axi_rresp(s_rresp[4*2 +: 2]), .s_axi_rlast(s_rlast[4]),
        .s_axi_rvalid(s_rvalid[4]), .s_axi_rready(s_rready[4]),
        .paddr(paddr), .psel(psel), .penable(penable), .pwrite(pwrite), .pwdata(pwdata),
        .pstrb(pstrb), .pprot(pprot), .prdata(prdata), .pready(pready), .pslverr(pslverr)
    );

    // debug-halt for Timer/WDT: debug_mode synchronised to pclk (= clk here)
    reg dbg_halt_q;
    always @(posedge clk or negedge sys_rst_n)
        if (!sys_rst_n) dbg_halt_q <= 1'b0; else dbg_halt_q <= debug_mode;

    wire irq_uart, irq_gpio, irq_timer, irq_wdt;

    apb_uart u_uart (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[0]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
        .prdata(prdata[0*32 +: 32]), .pready(pready[0]), .pslverr(pslverr[0]),
        .uart_tx_o(uart_tx_o), .uart_rx_i(uart_rx_i), .irq_o(irq_uart)
    );
    apb_gpio u_gpio (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[3]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
        .prdata(prdata[3*32 +: 32]), .pready(pready[3]), .pslverr(pslverr[3]),
        .gpio_i(gpio_i), .gpio_o(gpio_o), .gpio_oe(gpio_oe), .irq_o(irq_gpio)
    );
    apb_timer u_timer (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[4]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
        .prdata(prdata[4*32 +: 32]), .pready(pready[4]), .pslverr(pslverr[4]),
        .dbg_halt_i(dbg_halt_q), .irq_o(irq_timer)
    );
    apb_wdt u_wdt (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[5]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
        .prdata(prdata[5*32 +: 32]), .pready(pready[5]), .pslverr(pslverr[5]),
        .dbg_halt_i(dbg_halt_q), .irq_o(irq_wdt), .wdt_rst_o(wdt_rst)
    );

    wire irq_i2c, irq_spi, irq_can, irq_berr;

    apb_i2c u_i2c (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[1]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
        .prdata(prdata[1*32 +: 32]), .pready(pready[1]), .pslverr(pslverr[1]),
        .irq_o(irq_i2c),
        .scl_o(i2c_scl_o), .scl_oe(i2c_scl_oe), .scl_i(i2c_scl_i),
        .sda_o(i2c_sda_o), .sda_oe(i2c_sda_oe), .sda_i(i2c_sda_i)
    );
    apb_spi u_spi (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[2]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
        .prdata(prdata[2*32 +: 32]), .pready(pready[2]), .pslverr(pslverr[2]),
        .irq_o(irq_spi),
        .sck_o(spi_sck_o), .sck_oe(spi_sck_oe), .sck_i(spi_sck_i),
        .mosi_o(spi_mosi_o), .mosi_oe(spi_mosi_oe), .mosi_i(spi_mosi_i),
        .miso_i(spi_miso_i), .miso_o(spi_miso_o), .miso_oe(spi_miso_oe),
        .cs_n_o(spi_cs_n_o), .cs_n_oe(spi_cs_n_oe), .cs_n_i(spi_cs_n_i)
    );
    apb_can u_can (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[6]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
        .prdata(prdata[6*32 +: 32]), .pready(pready[6]), .pslverr(pslverr[6]),
        .irq_o(irq_can), .can_tx_o(can_tx_o), .can_rx_i(can_rx_i)
    );
    soc_sysctl u_sysctl (
        .pclk(clk), .presetn(sys_rst_n), .pclken(1'b1),
        .psel(psel[7]), .penable(penable), .pwrite(pwrite), .paddr(paddr[11:0]),
        .pwdata(pwdata), .pstrb(pstrb),
        .prdata(prdata[7*32 +: 32]), .pready(pready[7]), .pslverr(pslverr[7]),
        .rst_cause_i(rst_cause_full), .rst_cause_clr_o(rst_cause_clr),
        .has_lockstep_i(LOCKSTEP != 0), .has_ecc_i(MEM_ECC != 0 && MEM_READ_LATENCY != 0),
        .safety_flags_i(safety_flags), .safety_flags_clr_o(safety_flags_clr),
        .lockstep_cmp_en_i(lockstep_cmp_en), .lockstep_selftest_o(lockstep_selftest),
        .lockstep_err_clr_o(lockstep_err_clr), .major_rst_en_o(major_rst_en),
        .ecc_ce_i(mem_ce), .ecc_ue_i(mem_ue), .ecc_src_sram_i(mem_err_sram), .ecc_addr_i(mem_err_addr),
        .ecc_inject_o(ecc_inject),
        .berr_i(berr_evt), .berr_multi_i(berr_multi), .berr_addr_i(berr_addr), .berr_write_i(berr),
        .berr_fetch_i(ierr && !rerr && !berr), .berr_resp_i(berr_resp),
        .wfi_cg_en_o(wfi_cg_en), .irq_o(irq_berr)
    );

    assign irq_src = {7'b0, irq_berr, irq_can, irq_wdt, irq_timer, irq_gpio, irq_spi, irq_i2c, irq_uart};
endmodule

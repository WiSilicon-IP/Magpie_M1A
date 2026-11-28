// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// =============================================================================
// tb_axi_xbar.sv -- constrained-random testbench for axi_xbar
// -----------------------------------------------------------------------------
// 2 AXI master BFMs (I/D-side stand-ins, multiple outstanding, W may lead AW)
//   -> axi_xbar (default Magpie_M1A v2 map, NS = 5)
//   -> s0..s3: axi_mem_slave (random READY/VALID, SLVERR window)
//      s4    : axi_mem_slave, or with +define+USE_APB the real axi2apb bridge
//              with 7 apb_mem_slave (system-level bus test)
// Unmapped holes check DECERR from the internal default slave.
// Checkers: axi4_checker on every master port and every slave port,
//           apb4_checker on every PSEL (USE_APB).
// Plusargs: +NTXN=<n> per master (default 3000), +PCLKDIV=<n> (USE_APB)
// Result line: "TEST PASSED" / "TEST FAILED".
// =============================================================================
`timescale 1ns/1ps

module tb_axi_xbar;
    import axi_tb_pkg::*;
    import bus_sb_pkg::*;

    localparam int NM   = 2;
    localparam int NS   = 5;
    localparam int IDW  = 4;
    localparam int SIDW = IDW + 1;
    localparam int NSLV = 8;     // SoC v1: UART I2C SPI GPIO TIMER WDT CAN SYSCTL
`ifdef USE_APB
    // Magpie_M1A configuration: m0 = I-side (ROM + SRAM only), m1 = D-side (all)
    localparam logic [NM*NS-1:0] CONN = {5'b11111, 5'b00011};
`else
    localparam logic [NM*NS-1:0] CONN = {NM*NS{1'b1}};
`endif

    logic clk = 0, rst_n = 0;
    always #1 clk = ~clk;

    int pclkdiv = 1, pcnt = 0;
    logic pclken;
    always @(posedge clk) pcnt <= (pcnt + 1 >= pclkdiv) ? 0 : pcnt + 1;
    assign pclken = (pcnt == 0);

    // ---------------- master-side buses (flattened) ----------------
    logic [NM*IDW-1:0] s_awid, s_bid, s_arid, s_rid;
    logic [NM*32-1:0]  s_awaddr, s_araddr, s_wdata, s_rdata;
    logic [NM*8-1:0]   s_awlen, s_arlen;
    logic [NM*3-1:0]   s_awsize, s_arsize, s_awprot, s_arprot;
    logic [NM*2-1:0]   s_awburst, s_arburst, s_bresp, s_rresp;
    logic [NM*4-1:0]   s_awcache, s_arcache, s_wstrb;
    logic [NM-1:0]     s_awlock, s_arlock, s_awvalid, s_awready, s_wlast, s_wvalid, s_wready;
    logic [NM-1:0]     s_bvalid, s_bready, s_arvalid, s_arready, s_rlast, s_rvalid, s_rready;

    // ---------------- slave-side buses (flattened) ----------------
    logic [NS*SIDW-1:0] m_awid, m_bid, m_arid, m_rid;
    logic [NS*32-1:0]   m_awaddr, m_araddr, m_wdata, m_rdata;
    logic [NS*8-1:0]    m_awlen, m_arlen;
    logic [NS*3-1:0]    m_awsize, m_arsize, m_awprot, m_arprot;
    logic [NS*2-1:0]    m_awburst, m_arburst, m_bresp, m_rresp;
    logic [NS*4-1:0]    m_awcache, m_arcache, m_wstrb;
    logic [NS-1:0]      m_awlock, m_arlock, m_awvalid, m_awready, m_wlast, m_wvalid, m_wready;
    logic [NS-1:0]      m_bvalid, m_bready, m_arvalid, m_arready, m_rlast, m_rvalid, m_rready;

    axi_xbar #(.NM(NM), .NS(NS), .IDW(IDW), .MAXO(4), .CONN(CONN)) dut (
        .clk(clk), .rst_n(rst_n),
        .s_axi_awid(s_awid), .s_axi_awaddr(s_awaddr), .s_axi_awlen(s_awlen), .s_axi_awsize(s_awsize),
        .s_axi_awburst(s_awburst), .s_axi_awlock(s_awlock), .s_axi_awcache(s_awcache), .s_axi_awprot(s_awprot),
        .s_axi_awvalid(s_awvalid), .s_axi_awready(s_awready),
        .s_axi_wdata(s_wdata), .s_axi_wstrb(s_wstrb), .s_axi_wlast(s_wlast), .s_axi_wvalid(s_wvalid), .s_axi_wready(s_wready),
        .s_axi_bid(s_bid), .s_axi_bresp(s_bresp), .s_axi_bvalid(s_bvalid), .s_axi_bready(s_bready),
        .s_axi_arid(s_arid), .s_axi_araddr(s_araddr), .s_axi_arlen(s_arlen), .s_axi_arsize(s_arsize),
        .s_axi_arburst(s_arburst), .s_axi_arlock(s_arlock), .s_axi_arcache(s_arcache), .s_axi_arprot(s_arprot),
        .s_axi_arvalid(s_arvalid), .s_axi_arready(s_arready),
        .s_axi_rid(s_rid), .s_axi_rdata(s_rdata), .s_axi_rresp(s_rresp), .s_axi_rlast(s_rlast),
        .s_axi_rvalid(s_rvalid), .s_axi_rready(s_rready),
        .m_axi_awid(m_awid), .m_axi_awaddr(m_awaddr), .m_axi_awlen(m_awlen), .m_axi_awsize(m_awsize),
        .m_axi_awburst(m_awburst), .m_axi_awlock(m_awlock), .m_axi_awcache(m_awcache), .m_axi_awprot(m_awprot),
        .m_axi_awvalid(m_awvalid), .m_axi_awready(m_awready),
        .m_axi_wdata(m_wdata), .m_axi_wstrb(m_wstrb), .m_axi_wlast(m_wlast), .m_axi_wvalid(m_wvalid), .m_axi_wready(m_wready),
        .m_axi_bid(m_bid), .m_axi_bresp(m_bresp), .m_axi_bvalid(m_bvalid), .m_axi_bready(m_bready),
        .m_axi_arid(m_arid), .m_axi_araddr(m_araddr), .m_axi_arlen(m_arlen), .m_axi_arsize(m_arsize),
        .m_axi_arburst(m_arburst), .m_axi_arlock(m_arlock), .m_axi_arcache(m_arcache), .m_axi_arprot(m_arprot),
        .m_axi_arvalid(m_arvalid), .m_axi_arready(m_arready),
        .m_axi_rid(m_rid), .m_axi_rdata(m_rdata), .m_axi_rresp(m_rresp), .m_axi_rlast(m_rlast),
        .m_axi_rvalid(m_rvalid), .m_axi_rready(m_rready));

    // ---------------- masters + checkers ----------------
    genvar gm, gs;
    generate for (gm = 0; gm < NM; gm++) begin : g_m
        axi_master_bfm #(.NAME($sformatf("m%0d", gm)), .IDW(IDW)) u_bfm (
            .clk(clk), .rst_n(rst_n),
            .awid(s_awid[gm*IDW +: IDW]), .awaddr(s_awaddr[gm*32 +: 32]), .awlen(s_awlen[gm*8 +: 8]),
            .awsize(s_awsize[gm*3 +: 3]), .awburst(s_awburst[gm*2 +: 2]), .awlock(s_awlock[gm]),
            .awcache(s_awcache[gm*4 +: 4]), .awprot(s_awprot[gm*3 +: 3]), .awvalid(s_awvalid[gm]),
            .awready(s_awready[gm]),
            .wdata(s_wdata[gm*32 +: 32]), .wstrb(s_wstrb[gm*4 +: 4]), .wlast(s_wlast[gm]),
            .wvalid(s_wvalid[gm]), .wready(s_wready[gm]),
            .bid(s_bid[gm*IDW +: IDW]), .bresp(s_bresp[gm*2 +: 2]), .bvalid(s_bvalid[gm]), .bready(s_bready[gm]),
            .arid(s_arid[gm*IDW +: IDW]), .araddr(s_araddr[gm*32 +: 32]), .arlen(s_arlen[gm*8 +: 8]),
            .arsize(s_arsize[gm*3 +: 3]), .arburst(s_arburst[gm*2 +: 2]), .arlock(s_arlock[gm]),
            .arcache(s_arcache[gm*4 +: 4]), .arprot(s_arprot[gm*3 +: 3]), .arvalid(s_arvalid[gm]),
            .arready(s_arready[gm]),
            .rid(s_rid[gm*IDW +: IDW]), .rdata(s_rdata[gm*32 +: 32]), .rresp(s_rresp[gm*2 +: 2]),
            .rlast(s_rlast[gm]), .rvalid(s_rvalid[gm]), .rready(s_rready[gm]));
        axi4_checker #(.NAME($sformatf("chk_m%0d", gm)), .IDW(IDW), .MAX_WAIT(20000)) u_chk (
            .clk(clk), .rst_n(rst_n),
            .awid(s_awid[gm*IDW +: IDW]), .awaddr(s_awaddr[gm*32 +: 32]), .awlen(s_awlen[gm*8 +: 8]),
            .awsize(s_awsize[gm*3 +: 3]), .awburst(s_awburst[gm*2 +: 2]), .awvalid(s_awvalid[gm]),
            .awready(s_awready[gm]),
            .wdata(s_wdata[gm*32 +: 32]), .wstrb(s_wstrb[gm*4 +: 4]), .wlast(s_wlast[gm]),
            .wvalid(s_wvalid[gm]), .wready(s_wready[gm]),
            .bid(s_bid[gm*IDW +: IDW]), .bresp(s_bresp[gm*2 +: 2]), .bvalid(s_bvalid[gm]), .bready(s_bready[gm]),
            .arid(s_arid[gm*IDW +: IDW]), .araddr(s_araddr[gm*32 +: 32]), .arlen(s_arlen[gm*8 +: 8]),
            .arsize(s_arsize[gm*3 +: 3]), .arburst(s_arburst[gm*2 +: 2]), .arvalid(s_arvalid[gm]),
            .arready(s_arready[gm]),
            .rid(s_rid[gm*IDW +: IDW]), .rdata(s_rdata[gm*32 +: 32]), .rresp(s_rresp[gm*2 +: 2]),
            .rlast(s_rlast[gm]), .rvalid(s_rvalid[gm]), .rready(s_rready[gm]));
    end endgenerate

    // ---------------- slaves + checkers ----------------
    localparam logic [31:0] SBASE [NS] = '{32'h0000_0000, 32'h2000_0000, 32'h0200_0000,
                                           32'h0C00_0000, 32'h1000_0000};
`ifdef USE_APB
    localparam int NMEM = NS - 1;
`else
    localparam int NMEM = NS;
`endif

    generate for (gs = 0; gs < NS; gs++) begin : g_s
        if (gs < NMEM) begin : g_mem
            axi_mem_slave #(.NAME($sformatf("s%0d", gs)), .IDW(SIDW),
                            .ERR_LO(SBASE[gs] + 32'hF00), .ERR_HI(SBASE[gs] + 32'hFFF)) u_mem (
                .clk(clk), .rst_n(rst_n),
                .awid(m_awid[gs*SIDW +: SIDW]), .awaddr(m_awaddr[gs*32 +: 32]), .awlen(m_awlen[gs*8 +: 8]),
                .awsize(m_awsize[gs*3 +: 3]), .awburst(m_awburst[gs*2 +: 2]), .awvalid(m_awvalid[gs]),
                .awready(m_awready[gs]),
                .wdata(m_wdata[gs*32 +: 32]), .wstrb(m_wstrb[gs*4 +: 4]), .wlast(m_wlast[gs]),
                .wvalid(m_wvalid[gs]), .wready(m_wready[gs]),
                .bid(m_bid[gs*SIDW +: SIDW]), .bresp(m_bresp[gs*2 +: 2]), .bvalid(m_bvalid[gs]),
                .bready(m_bready[gs]),
                .arid(m_arid[gs*SIDW +: SIDW]), .araddr(m_araddr[gs*32 +: 32]), .arlen(m_arlen[gs*8 +: 8]),
                .arsize(m_arsize[gs*3 +: 3]), .arburst(m_arburst[gs*2 +: 2]), .arvalid(m_arvalid[gs]),
                .arready(m_arready[gs]),
                .rid(m_rid[gs*SIDW +: SIDW]), .rdata(m_rdata[gs*32 +: 32]), .rresp(m_rresp[gs*2 +: 2]),
                .rlast(m_rlast[gs]), .rvalid(m_rvalid[gs]), .rready(m_rready[gs]));
        end
        axi4_checker #(.NAME($sformatf("chk_s%0d", gs)), .IDW(SIDW), .MAX_WAIT(20000)) u_chk (
            .clk(clk), .rst_n(rst_n),
            .awid(m_awid[gs*SIDW +: SIDW]), .awaddr(m_awaddr[gs*32 +: 32]), .awlen(m_awlen[gs*8 +: 8]),
            .awsize(m_awsize[gs*3 +: 3]), .awburst(m_awburst[gs*2 +: 2]), .awvalid(m_awvalid[gs]),
            .awready(m_awready[gs]),
            .wdata(m_wdata[gs*32 +: 32]), .wstrb(m_wstrb[gs*4 +: 4]), .wlast(m_wlast[gs]),
            .wvalid(m_wvalid[gs]), .wready(m_wready[gs]),
            .bid(m_bid[gs*SIDW +: SIDW]), .bresp(m_bresp[gs*2 +: 2]), .bvalid(m_bvalid[gs]),
            .bready(m_bready[gs]),
            .arid(m_arid[gs*SIDW +: SIDW]), .araddr(m_araddr[gs*32 +: 32]), .arlen(m_arlen[gs*8 +: 8]),
            .arsize(m_arsize[gs*3 +: 3]), .arburst(m_arburst[gs*2 +: 2]), .arvalid(m_arvalid[gs]),
            .arready(m_arready[gs]),
            .rid(m_rid[gs*SIDW +: SIDW]), .rdata(m_rdata[gs*32 +: 32]), .rresp(m_rresp[gs*2 +: 2]),
            .rlast(m_rlast[gs]), .rvalid(m_rvalid[gs]), .rready(m_rready[gs]));
    end endgenerate

`ifdef USE_APB
    // ---------------- s4 = axi2apb + 7 APB completers ----------------
    logic [31:0]        paddr, pwdata;
    logic [NSLV-1:0]    psel, pready, pslverr;
    logic               penable, pwrite;
    logic [3:0]         pstrb;
    logic [2:0]         pprot;
    logic [NSLV*32-1:0] prdata;
    localparam int A = 4;

    axi2apb #(.IDW(SIDW), .NSLV(NSLV)) u_bridge (
        .clk(clk), .rst_n(rst_n), .pclken(pclken),
        .s_axi_awid(m_awid[A*SIDW +: SIDW]), .s_axi_awaddr(m_awaddr[A*32 +: 32]),
        .s_axi_awlen(m_awlen[A*8 +: 8]), .s_axi_awsize(m_awsize[A*3 +: 3]),
        .s_axi_awburst(m_awburst[A*2 +: 2]), .s_axi_awprot(m_awprot[A*3 +: 3]),
        .s_axi_awvalid(m_awvalid[A]), .s_axi_awready(m_awready[A]),
        .s_axi_wdata(m_wdata[A*32 +: 32]), .s_axi_wstrb(m_wstrb[A*4 +: 4]), .s_axi_wlast(m_wlast[A]),
        .s_axi_wvalid(m_wvalid[A]), .s_axi_wready(m_wready[A]),
        .s_axi_bid(m_bid[A*SIDW +: SIDW]), .s_axi_bresp(m_bresp[A*2 +: 2]),
        .s_axi_bvalid(m_bvalid[A]), .s_axi_bready(m_bready[A]),
        .s_axi_arid(m_arid[A*SIDW +: SIDW]), .s_axi_araddr(m_araddr[A*32 +: 32]),
        .s_axi_arlen(m_arlen[A*8 +: 8]), .s_axi_arsize(m_arsize[A*3 +: 3]),
        .s_axi_arburst(m_arburst[A*2 +: 2]), .s_axi_arprot(m_arprot[A*3 +: 3]),
        .s_axi_arvalid(m_arvalid[A]), .s_axi_arready(m_arready[A]),
        .s_axi_rid(m_rid[A*SIDW +: SIDW]), .s_axi_rdata(m_rdata[A*32 +: 32]),
        .s_axi_rresp(m_rresp[A*2 +: 2]), .s_axi_rlast(m_rlast[A]),
        .s_axi_rvalid(m_rvalid[A]), .s_axi_rready(m_rready[A]),
        .paddr(paddr), .psel(psel), .penable(penable), .pwrite(pwrite), .pwdata(pwdata),
        .pstrb(pstrb), .pprot(pprot), .prdata(prdata), .pready(pready), .pslverr(pslverr));

    genvar ga;
    generate for (ga = 0; ga < NSLV; ga++) begin : g_apb
        apb_mem_slave #(.NAME($sformatf("apb%0d", ga))) u_slv (
            .clk(clk), .rst_n(rst_n), .pclken(pclken), .paddr(paddr), .psel(psel[ga]),
            .penable(penable), .pwrite(pwrite), .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
            .prdata(prdata[ga*32 +: 32]), .pready(pready[ga]), .pslverr(pslverr[ga]));
        apb4_checker #(.NAME($sformatf("chk_apb%0d", ga)), .MAX_WAIT(16)) u_chk (
            .clk(clk), .rst_n(rst_n), .pclken(pclken), .paddr(paddr), .psel(psel[ga]),
            .penable(penable), .pwrite(pwrite), .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot),
            .prdata(prdata[ga*32 +: 32]), .pready(pready[ga]), .pslverr(pslverr[ga]));
    end endgenerate
`endif

    // ---------------- white-box: crossbar properties ----------------
    // a slave port never sees two masters' write bursts interleaved and
    // never gets VALID for an address outside its window
    generate for (gs = 0; gs < NS; gs++) begin : g_wb
        A_AW_IN_WINDOW: assert property (@(posedge clk) disable iff (!rst_n)
            m_awvalid[gs] |-> ((m_awaddr[gs*32 +: 32] & dut.S_MASK[gs*32 +: 32]) == dut.S_BASE[gs*32 +: 32]));
        A_AR_IN_WINDOW: assert property (@(posedge clk) disable iff (!rst_n)
            m_arvalid[gs] |-> ((m_araddr[gs*32 +: 32] & dut.S_MASK[gs*32 +: 32]) == dut.S_BASE[gs*32 +: 32]));
        // W beats only from the master that owns the write slot
        A_W_OWNER: assert property (@(posedge clk) disable iff (!rst_n)
            m_wvalid[gs] |-> (dut.g_slv[gs].wslot || dut.g_slv[gs].aw_any));
        // arbitration fairness / contention coverage
        C_AW_CONTENTION: cover property (@(posedge clk) disable iff (!rst_n)
            &dut.aw_req[gs*NM +: NM]);
        C_AR_CONTENTION: cover property (@(posedge clk) disable iff (!rst_n)
            &dut.ar_req[gs*NM +: NM]);
    end endgenerate

    // master-side: target switch stall happens (ordering rule exercised)
    generate for (gm = 0; gm < NM; gm++) begin : g_wbm
        C_AR_SWITCH_STALL: cover property (@(posedge clk) disable iff (!rst_n)
            s_arvalid[gm] && dut.g_mst[gm].rd_busy && !dut.g_mst[gm].ar_allow);
        C_AW_SWITCH_STALL: cover property (@(posedge clk) disable iff (!rst_n)
            s_awvalid[gm] && dut.g_mst[gm].wr_busy && !dut.g_mst[gm].aw_allow);
        C_MAXO_READ: cover property (@(posedge clk) disable iff (!rst_n)
            dut.g_mst[gm].rd_cnt == 4);
        C_MAXO_WRITE: cover property (@(posedge clk) disable iff (!rst_n)
            dut.g_mst[gm].wr_cnt == 4);
    end endgenerate

    covergroup cg_xbar @(posedge clk iff rst_n);
        option.per_instance = 1;
        aw_cont: coverpoint ($countones(dut.aw_req)) { bins one = {1}; bins two_plus = {[2:$]}; }
        ar_cont: coverpoint ($countones(dut.ar_req)) { bins one = {1}; bins two_plus = {[2:$]}; }
        rd_out0: coverpoint dut.g_mst[0].rd_cnt { bins c[] = {[0:4]}; }
        wr_out0: coverpoint dut.g_mst[0].wr_cnt { bins c[] = {[0:4]}; }
        rd_out1: coverpoint dut.g_mst[1].rd_cnt { bins c[] = {[0:4]}; }
        wr_out1: coverpoint dut.g_mst[1].wr_cnt { bins c[] = {[0:4]}; }
    endgroup
    cg_xbar u_cg_xbar = new();

    // ---------------- stimulus ----------------
    bus_model model;
    int ntxn = 3000;

    initial begin
        int done_m[NM];
        int phase = 0;
        axi_txn ph[$];
        region_t r;
        if (!$value$plusargs("NTXN=%d", ntxn)) ntxn = 3000;
        if (!$value$plusargs("PCLKDIV=%d", pclkdiv)) pclkdiv = 1;
`ifdef USE_APB
        $display("tb_axi_xbar (USE_APB): NTXN/master=%0d PCLKDIV=%0d", ntxn, pclkdiv);
        model = new(4 + NSLV + 1, NM);
`else
        $display("tb_axi_xbar: NTXN/master=%0d", ntxn);
        model = new(NS, NM);
`endif
        model.id_max = (1 << IDW) - 1;
        if (CONN != {NM*NS{1'b1}}) for (int mm = 0; mm < NM; mm++) model.conn[mm] = CONN[mm*NS +: NS];
        r = new("rom",   R_MEM, 32'h0000_0000, 32'h0000_4000, 10, 0, 32'h0000_0F00, 32'h0000_0FFF);
        model.regions.push_back(r);
        r = new("sram",  R_MEM, 32'h2000_0000, 32'h0002_0000, 20, 1, 32'h2000_0F00, 32'h2000_0FFF);
        model.regions.push_back(r);
        r = new("clint", R_MEM, 32'h0200_0000, 32'h0001_0000, 10, 2, 32'h0200_0F00, 32'h0200_0FFF);
        model.regions.push_back(r);
        r = new("plic",  R_MEM, 32'h0C00_0000, 32'h0400_0000, 10, 3, 32'h0C00_0F00, 32'h0C00_0FFF);
        model.regions.push_back(r);
`ifdef USE_APB
        r = new("apb",   R_APB, 32'h1000_0000, 32'h0001_0000, 20, 4, , , NSLV);
`else
        r = new("apb",   R_MEM, 32'h1000_0000, 32'h0001_0000, 15, 4, 32'h1000_0F00, 32'h1000_0FFF);
`endif
        model.regions.push_back(r);
        model.holes.push_back(32'h0000_4000);   // just above ROM
        model.holes.push_back(32'h2002_0000);   // just above SRAM
        model.holes.push_back(32'h0201_0000);   // just above CLINT
        model.holes.push_back(32'h1001_0000);   // just above APB
        model.holes.push_back(32'h4000_0000);
        model.holes.push_back(32'hFFFF_F000);
        model.hole_weight = 4;

        foreach (done_m[i]) done_m[i] = 0;
        g_m[0].u_bfm.max_outs = 8;
        g_m[1].u_bfm.max_outs = 8;

        repeat (5) @(posedge clk);
        rst_n = 1;
        repeat (5) @(posedge clk);

        while (done_m[0] < ntxn || done_m[1] < ntxn) begin
            int n;
            bit focus, focus_dir;
            model.new_phase();
            ph.delete();
            // vary traffic shape per phase
            case ($urandom_range(3))
                0: begin g_m[0].u_bfm.gap_pct = 0;  g_m[1].u_bfm.gap_pct = 0;  end
                1: begin g_m[0].u_bfm.gap_pct = 50; g_m[1].u_bfm.gap_pct = 10; end
                default: begin g_m[0].u_bfm.gap_pct = 20; g_m[1].u_bfm.gap_pct = 20; end
            endcase
            g_m[0].u_bfm.bp_pct = $urandom_range(50);
            g_m[1].u_bfm.bp_pct = $urandom_range(50);
            // focus phase (1 in 4): one region, one direction, no gaps ->
            // fills the per-master outstanding limit (MAXO) and makes both
            // masters contend for the same slave port
            focus     = ($urandom_range(3) == 0);
            focus_dir = $urandom_range(1);
            model.only_region = focus ? $urandom_range(model.regions.size() - 1) : -1;
            if (focus) begin
                g_m[0].u_bfm.gap_pct = 0; g_m[1].u_bfm.gap_pct = 0;
            end
            // a phase: interleave transactions of both masters
            n = focus ? $urandom_range(24, 8) : $urandom_range(16, 2);
            for (int i = 0; i < n; i++) begin
                automatic int m = $urandom_range(NM - 1);
                axi_txn t;
                if (done_m[m] >= ntxn) m = 1 - m;
                if (done_m[m] >= ntxn) break;
                t = model.gen(m, focus, focus_dir);
                if (t == null) continue;
                ph.push_back(t);
                done_m[m]++;
            end
            // issue per master in parallel so both have traffic outstanding
            fork
                fork
                    begin
                        foreach (ph[i]) if (ph[i].mst == 0) g_m[0].u_bfm.issue(ph[i]);
                        g_m[0].u_bfm.wait_idle();
                    end
                    begin
                        foreach (ph[i]) if (ph[i].mst == 1) g_m[1].u_bfm.issue(ph[i]);
                        g_m[1].u_bfm.wait_idle();
                    end
                join
                begin repeat (400000) @(posedge clk); $fatal(1, "timeout in phase %0d", phase); end
            join_any
            disable fork;
            foreach (ph[i]) model.check(ph[i], (ph[i].t_done - ph[i].t_issue) / 2);
            g_m[0].u_bfm.done_q.delete();
            g_m[1].u_bfm.done_q.delete();
            phase++;
        end

        repeat (20) @(posedge clk);
        $display("------------------------------------------------------------");
        $display("tb_axi_xbar: txns=%0d read-beats=%0d scoreboard-fail=%0d bfm-err=%0d/%0d chk-fail=%0d",
                 model.n_checked, model.n_beats, model.n_fail,
                 g_m[0].u_bfm.n_err, g_m[1].u_bfm.n_err, chk_fails());
        $display("coverage: txn=%0.2f%% xbar=%0.2f%%",
                 model.cg_txn.get_inst_coverage(), u_cg_xbar.get_inst_coverage());
        if (model.n_fail == 0 && g_m[0].u_bfm.n_err == 0 && g_m[1].u_bfm.n_err == 0 && chk_fails() == 0)
            $display("TEST PASSED");
        else
            $display("TEST FAILED");
        $finish;
    end

    function automatic int chk_fails();
        int s = g_m[0].u_chk.n_fail + g_m[1].u_chk.n_fail;
        s += g_s[0].u_chk.n_fail + g_s[1].u_chk.n_fail + g_s[2].u_chk.n_fail;
        s += g_s[3].u_chk.n_fail + g_s[4].u_chk.n_fail;
`ifdef USE_APB
        s += g_apb[0].u_chk.n_fail + g_apb[1].u_chk.n_fail + g_apb[2].u_chk.n_fail;
        s += g_apb[3].u_chk.n_fail + g_apb[4].u_chk.n_fail + g_apb[5].u_chk.n_fail;
        s += g_apb[6].u_chk.n_fail + g_apb[7].u_chk.n_fail;
`endif
        return s;
    endfunction

endmodule

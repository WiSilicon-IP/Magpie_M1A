// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// fv_sec_dbg -- HSR-DBG-01 proof: dm (AUTH=1) driven by soc_sec with an
// unconstrained DMI request stream, unconstrained APB, unconstrained OTP hashes
// and debugger authdata. Assumption: the lifecycle input is constant and is not
// DEV (0xA5) or RMA (0xC3), i.e. PROD or any invalid code.
// Properties (all cycles after reset):
//   S01 halt_req, resume_req and ndmreset stay 0
//   S02 no abstract register access (acc_en = 0)
//   S03 no system-bus transaction (SBA AR/AW/W valid = 0) and sbcs.sbasize reads 0
//   S04 dmstatus.authenticated reads 0
//   S05 reads of any DM register other than dmstatus/dmcontrol/authdata return 0
//   S06 soc_sec reports lc_prod = 1 and never asserts SBA enable / authenticated
module fv_sec_dbg (
    input wire        clk,
    input wire        dmi_req_en, dmi_req_write,
    input wire [6:0]  dmi_req_addr,
    input wire [31:0] dmi_req_data,
    input wire        hart_halted, hart_havereset,
    input wire [31:0] acc_rdata, input wire acc_err,
    input wire        sba_awready, sba_wready, sba_bvalid, sba_arready, sba_rvalid,
    input wire [1:0]  sba_bresp, sba_rresp, input wire [31:0] sba_rdata,
    input wire        psel, penable, pwrite, input wire [11:0] paddr,
    input wire [31:0] pwdata, input wire [3:0] pstrb,
    input wire [7:0]  lc_state_i, input wire otp_valid_i,
    input wire [255:0] rot_hash, unlock_hash, input wire [31:0] min_ver
);
    reg init = 1'b1;
    always @(posedge clk) init <= 1'b0;
    wire rst_n = !init;

    // lifecycle: constant, not DEV / RMA
    reg [7:0] lc0; reg ov0;
    always @(posedge clk) if (init) begin lc0 <= lc_state_i; ov0 <= otp_valid_i; end
    always @* begin
        assume (lc_state_i != 8'hA5 && lc_state_i != 8'hC3);
        if (!init) assume (lc_state_i == lc0);
    end

    wire auth_ok, authbusy, sba_en, ad_we, lc_prod, viol, irq;
    wire [31:0] ad_wd, ad_rd, resp, prdata;
    wire [1:0]  resp_op;
    wire pready, pslverr;
    wire halt_req, resume_req, ndmreset, acc_en, acc_write, sba_busy;
    wire [15:0] acc_regno; wire [31:0] acc_wdata;
    wire [31:0] awaddr, wdata, araddr; wire [3:0] wstrb;
    wire awvalid, wvalid, bready, arvalid, rready;
    wire [63:0] nr, nw;

    soc_sec u_sec (
        .clk(clk), .por_rst_n(rst_n), .sys_rst_n(rst_n),
        .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr), .pwdata(pwdata), .pstrb(pstrb),
        .prdata(prdata), .pready(pready), .pslverr(pslverr),
        .lc_state_i(lc_state_i), .otp_valid_i(otp_valid_i), .otp_rot_key_hash_i(rot_hash),
        .otp_dbg_unlock_hash_i(unlock_hash), .otp_min_version_i(min_ver),
        .dbg_authenticated_o(auth_ok), .dbg_authbusy_o(authbusy), .dbg_sba_en_o(sba_en),
        .dbg_authdata_we_i(ad_we), .dbg_authdata_wdata_i(ad_wd), .dbg_authdata_rdata_o(ad_rd),
        .lc_prod_o(lc_prod), .sec_viol_o(viol), .irq_o(irq));
    dm #(.AUTH(1)) u_dm (
        .clk(clk), .rst(!rst_n), .sys_rst_n(rst_n),
        .dmi_req_en(dmi_req_en), .dmi_req_addr(dmi_req_addr), .dmi_req_write(dmi_req_write),
        .dmi_req_data(dmi_req_data), .dmi_resp_data(resp), .dmi_resp_op(resp_op),
        .halt_req(halt_req), .resume_req(resume_req), .ndmreset(ndmreset),
        .hart_halted(hart_halted), .hart_havereset(hart_havereset),
        .acc_en(acc_en), .acc_write(acc_write), .acc_regno(acc_regno), .acc_wdata(acc_wdata),
        .acc_rdata(acc_rdata), .acc_err(acc_err),
        .sba_awaddr(awaddr), .sba_awvalid(awvalid), .sba_awready(sba_awready),
        .sba_wdata(wdata), .sba_wstrb(wstrb), .sba_wvalid(wvalid), .sba_wready(sba_wready),
        .sba_bresp(sba_bresp), .sba_bvalid(sba_bvalid), .sba_bready(bready),
        .sba_araddr(araddr), .sba_arvalid(arvalid), .sba_arready(sba_arready),
        .sba_rdata(sba_rdata), .sba_rresp(sba_rresp), .sba_rvalid(sba_rvalid), .sba_rready(rready),
        .sba_busy(sba_busy), .dmi_reads(nr), .dmi_writes(nw),
        .auth_ok_i(auth_ok), .authbusy_i(authbusy), .sba_en_i(sba_en),
        .authdata_we_o(ad_we), .authdata_wdata_o(ad_wd), .authdata_rdata_i(ad_rd));

    wire visible = dmi_req_addr == 7'h10 || dmi_req_addr == 7'h11 || dmi_req_addr == 7'h30;
    always @* if (!init) begin
        S01: assert (!halt_req && !resume_req && !ndmreset);
        S02: assert (!acc_en);
        S03: assert (!arvalid && !awvalid && !wvalid && !sba_busy);
        S03b: assert (!(dmi_req_addr == 7'h38) || resp[11:5] == 7'd0);
        S04: assert (!(dmi_req_addr == 7'h11) || resp[7] == 1'b0);
        S05: assert (visible || resp == 32'h0);
        S06: assert (lc_prod && !sba_en && !auth_ok);
    end
endmodule

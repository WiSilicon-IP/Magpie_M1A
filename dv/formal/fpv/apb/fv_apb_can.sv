// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// APB checker assumptions sample phases only on enabled clock edges.
module fv_apb_can (
    input wire pclk, pclken, psel, penable, pwrite,
    input wire [11:0] paddr,
    input wire [31:0] pwdata,
    input wire [3:0] pstrb,
    input wire [2:0] pprot,
    input wire [11:0] alt_addr,
    input wire [31:0] alt_data,
    input wire can_rx_i
);
    reg init = 1'b1;
    always @(posedge pclk) init <= 1'b0;
    wire presetn = !init;
    wire [31:0] prdata;
    wire pready, pslverr, irq_o, shadow_irq;
    wire safe_diverge = !(pclken && psel && penable);
    apb_can u_dut (.pclk(pclk), .presetn(presetn), .pclken(pclken),
      .psel(psel), .penable(penable), .pwrite(pwrite), .paddr(paddr),
      .pwdata(pwdata), .pstrb(pstrb), .pprot(pprot), .prdata(prdata),
      .pready(pready), .pslverr(pslverr), .irq_o(irq_o), .can_rx_i(can_rx_i));
`ifdef APB_IRQ
    apb_can u_shadow (.pclk(pclk), .presetn(presetn), .pclken(pclken),
      .psel(psel), .penable(penable), .pwrite(pwrite),
      .paddr(safe_diverge ? alt_addr : paddr), .pwdata(safe_diverge ? alt_data : pwdata),
      .pstrb(pstrb), .pprot(pprot), .irq_o(shadow_irq), .can_rx_i(can_rx_i));
`endif
    wire [31:0] cfg = u_dut.t_d0;
    wire [31:0] bmask = {{8{pstrb[3]}},{8{pstrb[2]}},{8{pstrb[1]}},{8{pstrb[0]}}};
    wire cfg_write = pclken && psel && penable && pwrite && paddr[11:2] == 10'h12;
    wire decoded = paddr[11:2] == 10'h0 || paddr[11:2] == 10'h1 || paddr[11:2] == 10'h2 || paddr[11:2] == 10'h3 || paddr[11:2] == 10'h4 || paddr[11:2] == 10'h5 || paddr[11:2] == 10'h6 || paddr[11:2] == 10'h7 || paddr[11:2] == 10'h8 || paddr[11:2] == 10'h9 || paddr[11:2] == 10'ha || paddr[11:2] == 10'hb || paddr[11:2] == 10'h10 || paddr[11:2] == 10'h11 || paddr[11:2] == 10'h12 || paddr[11:2] == 10'h13 || paddr[11:2] == 10'h14 || paddr[11:2] == 10'h15 || paddr[11:2] == 10'h16 || paddr[11:2] == 10'h17 || paddr[11:2] == 10'h3ff;
    reg seen_enabled = 0;
    reg prev_setup, prev_wait, prev_done;
    reg [51:0] prev_payload;
    reg past_valid = 0;
    always @(posedge pclk) begin
      past_valid <= 1;
      if (!presetn) seen_enabled <= 0;
      else begin
        if (pclken) begin
          assume (!penable || psel);
          if (psel && !pwrite) assume (pstrb == 0);
          if (!seen_enabled) assume (!penable);
          if (seen_enabled) begin
            if (prev_setup || prev_wait) begin
              assume (psel && penable);
              assume ({paddr,pwrite,pwdata,pstrb,pprot} == prev_payload);
            end
            if (prev_done) assume (!penable);
          end
          seen_enabled <= 1;
          prev_setup <= psel && !penable;
          prev_wait <= psel && penable && !pready;
          prev_done <= psel && penable && pready;
          prev_payload <= {paddr,pwrite,pwdata,pstrb,pprot};
        end
`ifndef APB_IRQ
        A1: if (psel && penable) assert (pready);
        A2: assert (pslverr == (psel && penable && !decoded));
        A5: if (psel && penable && !pwrite && paddr[11:2] == 10'h3ff)
          assert (prdata == 32'h43410100);

        if (psel && penable && !pwrite && paddr[11:2] == 10'h12)
          A4_read: assert ((prdata & 32'hffffffff) == cfg);
        if (past_valid && $past(presetn)) begin
          if (!$past(cfg_write)) A3: assert (cfg == $past(cfg));
          if ($past(cfg_write)) A4_write: assert (cfg == (($past(cfg) & ~$past(bmask)) | ($past(pwdata) & $past(bmask) & 32'hffffffff)));
        end
`else
        A6: assert (irq_o == shadow_irq);
`endif
      end
    end
endmodule

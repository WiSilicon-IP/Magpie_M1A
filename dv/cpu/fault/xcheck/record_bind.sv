// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
// Records the core's memory inputs every cycle (xcheck_vec.txt: "resetn i_mem_rdata d_mem_rdata"),
// sampled just before the rising edge, for the TCL-FI SBY cross-check (dv/cpu/fault/xcheck).
`timescale 1ns/1ns
module xcheck_record(input clk, input resetn, input [31:0] i_mem_rdata, input [31:0] d_mem_rdata);
    integer fd, n = 0;
    initial fd = $fopen("xcheck_vec.txt", "w");
    always @(negedge clk) if (n < 400) begin
        $fdisplay(fd, "%b %h %h", resetn, i_mem_rdata, d_mem_rdata); n = n + 1;
    end
endmodule
bind core xcheck_record u_xrec(.clk(clk), .resetn(resetn), .i_mem_rdata(i_mem_rdata), .d_mem_rdata(d_mem_rdata));

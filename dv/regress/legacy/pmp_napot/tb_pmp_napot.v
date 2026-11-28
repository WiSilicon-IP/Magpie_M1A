// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
// Copyright (c) 2026 WiSilicon. All rights reserved.
// Magpie_M1A — see LICENSE for terms.
`timescale 1ns/1ns
module tb_pmp_napot;
reg [255:0] addr=0;
reg [63:0] cfg=0;
reg [31:0] req=0;
reg rd=1, wr=0, ex=0;
wire fault;
pmp #(.PMP_ENTRIES(8)) dut(addr,cfg,req,ex,wr,rd,fault);
task check;
input [31:0] a, p;
input [7:0] c;
input expected;
begin
 addr[31:0]=p; cfg[7:0]=c; req=a; #1;
 if (fault !== expected) begin $display("FAIL: req=%h pmpaddr=%h cfg=%h fault=%b expected=%b",a,p,c,fault,expected); $fatal; end
end
endtask
initial begin
 // Locked NAPOT deny, then allow, with boundaries from 8 bytes to 4 GiB.
 check(32'h0,32'h00000000,8'h98,1);
 check(32'h8,32'h00000000,8'h98,0);
 check(32'h7fffffff,32'h0fffffff,8'h98,1);
 check(32'h80000000,32'h0fffffff,8'h98,0);
 check(32'hffffffff,32'h1fffffff,8'h98,1);
 check(32'h80000000,32'hffffffff,8'h98,1);
 check(32'hffffffff,32'hffffffff,8'h99,0);
 wr=1; rd=0;
 check(32'hffffffff,32'hffffffff,8'h99,1);
 check(32'hffffffff,32'hffffffff,8'h9b,0);
 $display("PASS: NAPOT boundaries and permissions"); $finish;
end
endmodule

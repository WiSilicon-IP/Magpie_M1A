`timescale 1ns/1ps
module reset_tb;
reg clk=0,por_n=0,wdt=0,dbg=0; always #5 clk=~clk;
wire sys,por; wire [2:0] cause;
soc_rstgen #(.HOLD(3)) dut(clk,por_n,wdt,dbg,1'b0,2'b0,4'b0,2'b0,sys,por,cause,,);
initial begin
 repeat(2) @(negedge clk); por_n=1; wait(sys); @(negedge clk); wdt=1; #1;
 if(sys!==1) $fatal(1,"request asserted before clock");
 @(posedge clk); #1; if(sys!==0) $fatal(1,"request not sampled");
 @(negedge clk); wdt=0; wait(sys); @(negedge clk); dbg=1; #1;
 if(sys!==1) $fatal(1,"debug asserted before clock");
 @(posedge clk); #1; if(sys!==0) $fatal(1,"debug not sampled");
 $display("PASS reset registered requests"); $finish;
end
initial begin #1000; $fatal(1,"timeout"); end
endmodule

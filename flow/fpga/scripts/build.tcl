# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# Non-project Vivado build of the Magpie M1A SoC for one board.
#   vivado -mode batch -source flow/fpga/scripts/build.tcl -tclargs <board> <outdir> <rom_prefix> <clk_div>
# <board>      pynq_z2 | zcu104  (flow/fpga/boards/<board>/{<board>_top.v,<board>.xdc,board.tcl})
# <rom_prefix> path prefix of the ROM byte-lane init files (<prefix>.b0..b3)
# <clk_div>    MMCM output divider (board.tcl documents the VCO)
# Products in <outdir>: magpie_<board>.bit, routed.dcp, rom.mmi (updatemem),
# reports/{timing_summary,utilization,clock_utilization,drc,methodology}.rpt,
# summary.txt. Exit status 2 if timing is not met.

lassign $argv board outdir rom_prefix clk_div
# Shared server (Hans: keep CPU < 70 %): cap Vivado threads, override with VIVADO_THREADS.
set_param general.maxThreads [expr {[info exists ::env(VIVADO_THREADS)] ? $::env(VIVADO_THREADS) : 2}]
set root [file normalize [file join [file dirname [info script]] .. .. ..]]
set ps_bd 0
source [file join $root flow fpga boards $board board.tcl]   ;# sets part, top, clk_pin [, board_part, ps_bd]
file mkdir $outdir/reports

# --------------------------------------------------------------- PS block design (PYNQ overlay boards)
# In-memory project, BD generated with global synthesis (no OOC runs), so the
# rest of the flow stays non-project. The .hwh for PYNQ is copied next to the bit.
set generics [list "ROM_HEX=\"[file normalize $rom_prefix]\""]
if {$ps_bd} {
    create_project -in_memory -part $part
    set_property board_part $board_part [current_project]
    set_property target_language Verilog [current_project]
    source [file join $root flow fpga boards $board bd.tcl]
    file delete -force $outdir/bd
    set bd [magpie_ps_bd $outdir/bd]
    set_property synth_checkpoint_mode None $bd
    generate_target all $bd
    read_verilog [make_wrapper -files $bd -top]
    set hwh [glob -nocomplain $outdir/bd/magpie_ps/hw_handoff/*.hwh]
    lappend generics CLK_HZ=[expr {int($vco_mhz * 1e6 + 0.5)}]
} else {
    lappend generics CLK_DIV=$clk_div
}

# --------------------------------------------------------------- sources
source [file join $root flow fpga scripts filelist.tcl]
lassign [magpie_fpga_filelist $root] srcs incdirs
lappend srcs [file join $root flow fpga boards $board ${board}_top.v]
if {$ps_bd} { lappend srcs [file join $root flow fpga rtl magpie_pynq_ctrl.v] }
read_verilog $srcs
read_xdc [file join $root flow fpga boards $board $board.xdc]

# --------------------------------------------------------------- implement
set rom [file normalize $rom_prefix]
set gargs {}
foreach g $generics { lappend gargs -generic $g }
synth_design -top $top -part $part -include_dirs $incdirs {*}$gargs \
    -flatten_hierarchy rebuilt -directive PerformanceOptimized
write_checkpoint -force $outdir/synth.dcp
report_utilization -file $outdir/reports/utilization_synth.rpt
opt_design
place_design -directive ExtraTimingOpt
phys_opt_design -directive AggressiveExplore
route_design -directive AggressiveExplore
set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
if {$wns < 0} { phys_opt_design -directive AggressiveExplore }
write_checkpoint -force $outdir/routed.dcp

report_timing_summary -max_paths 20 -report_unconstrained -file $outdir/reports/timing_summary.rpt
report_utilization -hierarchical -hierarchical_depth 3 -file $outdir/reports/utilization_hier.rpt
report_utilization -file $outdir/reports/utilization.rpt
report_clock_utilization -file $outdir/reports/clock_utilization.rpt
report_drc -file $outdir/reports/drc.rpt
report_methodology -file $outdir/reports/methodology.rpt

set wns  [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set whs  [get_property SLACK [get_timing_paths -max_paths 1 -hold]]
set clk  [lindex [get_clocks -of_objects [get_pins $clk_pin]] 0]
set per  [get_property PERIOD $clk]
set fail [llength [get_timing_paths -max_paths 1 -slack_lesser_than 0 -setup -hold]]

# --------------------------------------------------------------- bitstream + MMI
write_bitstream -force $outdir/magpie_$board.bit
source [file join $root flow fpga scripts gen_mmi.tcl]
magpie_write_mmi $outdir/rom.mmi $part
if {$ps_bd} {
    if {[llength $hwh] != 1} { set hwh [glob -nocomplain $outdir/bd/magpie_ps/hw_handoff/*.hwh $outdir/bd/*/hw_handoff/*.hwh] }
    # PYNQ's hwh parser expects every address segment to belong to a block; drop the
    # segment of the external M_AXI port (magpie_run.py maps 0x4000_0000 by address).
    set fh [open [lindex $hwh 0]]; set txt [read $fh]; close $fh
    set out {}
    foreach line [split $txt \n] {
        if {[string match {*<MEMRANGE *INSTANCE="M_AXI"*} $line]} continue
        lappend out $line
    }
    set fh [open $outdir/magpie_$board.hwh w]; puts -nonewline $fh [join $out \n]; close $fh
}

set f [open $outdir/summary.txt w]
puts $f "board      $board"
puts $f "part       $part"
puts $f "clock      [format %.3f $per] ns ([format %.2f [expr {1000.0/$per}]] MHz)"
puts $f "WNS        $wns ns"
puts $f "WHS        $whs ns"
puts $f "timing     [expr {$fail ? {VIOLATED} : {MET}}]"
puts $f "rom_init   $rom"
foreach line [split [report_utilization -return_string] \n] {
    if {[regexp {^\|\s*(Slice LUTs|CLB LUTs|Slice Registers|CLB Registers|Block RAM Tile|DSPs)\s*\|} $line]} {
        puts $f "util       $line"
    }
}
close $f
puts [read [open $outdir/summary.txt]]
if {$fail} { exit 2 }

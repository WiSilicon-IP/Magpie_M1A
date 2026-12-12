# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# Program each firmware bitstream over JTAG and capture the console result.
#   vivado -mode batch -source flow/fpga/scripts/board_run.tcl -tclargs <bitdir> <tty|-> <seconds> [ex ...]
# <bitdir>  build/fpga/<board>_<MHz>mhz/bit (from flow/fpga/build.sh all|swap)
# <tty>     console serial device (115200 8N1), e.g. /dev/ttyUSB0; "-" = program only
# Prints "BOARD <ex> PASS|FAIL|NORESULT" per example and writes <bitdir>/board_<ex>.log.
# Needs a hw_server reachable on localhost:3121 (started automatically by
# connect_hw_server) and the board JTAG cable visible to it.

lassign $argv bitdir tty secs
set exs [lrange $argv 3 end]
if {[llength $exs] == 0} {
    foreach b [lsort [glob -directory $bitdir *.bit]] { lappend exs [file rootname [file tail $b]] }
}
open_hw_manager
connect_hw_server -allow_non_jtag
open_hw_target
set dev [lindex [get_hw_devices -filter {PART =~ xc7z* || PART =~ xczu*}] 0]
if {$dev eq ""} { set dev [lindex [get_hw_devices] 0] }
current_hw_device $dev
puts "JTAG device: $dev ([get_property PART $dev])"

set summary {}
foreach ex $exs {
    set text ""
    if {$tty ne "-"} {
        set fh [open $tty r+]
        fconfigure $fh -mode 115200,n,8,1 -blocking 0 -translation binary -buffering none
        read $fh                                   ;# drop stale bytes
    }
    set_property PROGRAM.FILE [file join $bitdir $ex.bit] $dev
    program_hw_devices $dev
    if {$tty ne "-"} {
        set t_end [expr {[clock milliseconds] + 1000 * $secs}]
        while {[clock milliseconds] < $t_end} {
            append text [read $fh]
            if {[regexp "\\\[$ex\\\] (PASS|FAIL)" $text]} { after 200; append text [read $fh]; break }
            after 50
        }
        close $fh
    }
    set lf [open [file join $bitdir board_$ex.log] w]; puts -nonewline $lf $text; close $lf
    set res NORESULT
    if {[regexp "\\\[$ex\\\] PASS" $text]} { set res PASS } elseif {[regexp "\\\[$ex\\\] FAIL\[^\n\]*" $text m]} { set res "FAIL ($m)" }
    if {$tty eq "-"} { set res PROGRAMMED }
    puts "BOARD $ex $res"
    lappend summary "$ex $res"
}
puts "\n==== board summary ===="
foreach s $summary { puts $s }
close_hw_target

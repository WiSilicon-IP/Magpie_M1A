# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# magpie_fpga_filelist <root> -> {sources incdirs}
# Expands soc/rtl/magpie_soc.f (root-relative, nested -f, +incdir+), drops the
# ASIC memory wrapper and adds the FPGA shell. Shared by build.tcl and lint.

proc magpie_expand_f {root f srcs_var inc_var} {
    upvar $srcs_var srcs $inc_var incs
    set fh [open [file join $root $f]]
    foreach line [split [read $fh] \n] {
        set line [string trim [regsub {//.*$} $line ""]]
        if {$line eq ""} continue
        if {[regexp {^-f\s+(\S+)} $line -> sub]} {
            magpie_expand_f $root $sub srcs incs
        } elseif {[regexp {^\+incdir\+(\S+)} $line -> d]} {
            lappend incs [file join $root $d]
        } elseif {[string index $line 0] ne "+" && [string index $line 0] ne "-"} {
            lappend srcs [file join $root $line]
        }
    }
    close $fh
}

proc magpie_fpga_filelist {root} {
    set srcs {}; set incs {}
    magpie_expand_f $root soc/rtl/magpie_soc.f srcs incs
    set out {}
    foreach s $srcs {
        if {[string match */ip/sys/soc_mem/rtl/soc_mem_t28.v $s]} continue
        if {[lsearch -exact $out $s] < 0} { lappend out $s }
    }
    foreach s {soc_mem_fpga.v fpga_selftest_slaves.v magpie_fpga_core.v} {
        lappend out [file join $root flow fpga rtl $s]
    }
    return [list $out [lsort -unique $incs]]
}

# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
set_fml_appmode FPV
set design __MOD__
read_file -top $design -format sverilog -sva -vcs {+incdir+@ROOT@/rtl @ROOT@/rtl/__MOD__.v @ROOT@/formal/__MOD___assert_bind.sv}
# sequential blocks add clock/reset setup via dv/formal/vcf/<mod>_extra.tcl
@EXTRA@
check_fv -block
redirect -file @OUT@/report_fv.txt {report_fv}
redirect -file @OUT@/report_fv_verbose.txt {report_fv -verbose -no_summary}
set fp [open @OUT@/props.tsv w]
puts $fp "property\tstatus"
foreach_in_collection prop [get_props -usage assert] {
    puts $fp "[get_attribute $prop name]\t[get_attribute $prop status]"
}
close $fp
quit

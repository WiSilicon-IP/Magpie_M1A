# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# magpie_write_mmi <file> <part>
# Memory-map info for updatemem: the 16 KB boot ROM is four RAMB36 (one per
# byte lane, 4K x 9 mode) under */g_tmem.u_rom/g_lane[l]. Run on the routed
# design. Swap firmware without re-implementing:
#   updatemem -meminfo rom.mmi -data rom.mem -proc magpie_rom -bit in.bit -out out.bit -force

proc magpie_write_mmi {file part} {
    set lanes {}
    for {set l 0} {$l < 4} {incr l} {
        set c [get_cells -hier -filter "REF_NAME =~ RAMB* && NAME =~ *u_rom/g_lane\[$l\]*"]
        if {[llength $c] != 1} { error "gen_mmi: ROM lane $l maps to [llength $c] BRAM cells ($c), expected 1" }
        set ptype [get_property PRIMITIVE_TYPE $c]
        set width [get_property READ_WIDTH_A $c]
        if {![string match *RAMB36* $ptype] || $width != 9} {
            error "gen_mmi: ROM lane $l is $ptype width $width, expected RAMB36 x9"
        }
        regexp {RAMB36_(X\d+Y\d+)} [get_property LOC $c] -> xy
        lappend lanes [list $l $xy]
    }
    set fh [open $file w]
    puts $fh {<?xml version="1.0" encoding="UTF-8"?>}
    puts $fh {<MemInfo Version="1" Minor="0">}
    puts $fh {  <Processor Endianness="Little" InstPath="magpie_rom">}
    puts $fh {    <AddressSpace Name="rom" Begin="0" End="16383">}
    puts $fh {      <BusBlock>}
    foreach lx [lsort -integer -decreasing -index 0 $lanes] {
        lassign $lx l xy
        puts $fh "        <BitLane MemType=\"RAMB32\" Placement=\"$xy\">"
        puts $fh "          <DataWidth MSB=\"[expr {8*$l+7}]\" LSB=\"[expr {8*$l}]\"/>"
        puts $fh {          <AddressRange Begin="0" End="4095"/>}
        puts $fh {          <Parity ON="false" NumBits="0"/>}
        puts $fh {        </BitLane>}
    }
    puts $fh {      </BusBlock>}
    puts $fh {    </AddressSpace>}
    puts $fh {  </Processor>}
    puts $fh {  <Config>}
    puts $fh "    <Option Name=\"Part\" Val=\"$part\"/>"
    puts $fh {  </Config>}
    puts $fh {</MemInfo>}
    close $fh
}

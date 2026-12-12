# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
#
# PYNQ-Z2 PS block design for the PYNQ-overlay build: Zynq PS7 with the
# board preset, FCLK_CLK0 = vco_mhz from board.tcl, default 40 MHz (SoC + AXI clock), M_AXI_GP0 converted to
# an external AXI4-Lite master "M_AXI" at 0x4000_0000 (4 KB) for
# magpie_pynq_ctrl. Sourced by flow/fpga/scripts/build_ps.tcl inside a project.
# Sets ::bd_file.

proc magpie_ps_bd {bd_dir} {
    global vco_mhz
    set hz [expr {int($vco_mhz * 1e6 + 0.5)}]
    create_bd_design -dir $bd_dir magpie_ps
    set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 ps7_0]
    apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 \
        -config {make_external "FIXED_IO, DDR" apply_board_preset "1" Master "Disable" Slave "Disable"} $ps
    set_property -dict [list \
        CONFIG.PCW_USE_M_AXI_GP0 {1} \
        CONFIG.PCW_EN_CLK0_PORT {1} \
        CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ $vco_mhz \
        CONFIG.PCW_USE_FABRIC_INTERRUPT {0} \
    ] $ps

    set psr [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 psr_0]
    set sc  [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:1.0 sc_0]
    set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {1}] $sc

    set m_axi [create_bd_intf_port -mode Master -vlnv xilinx.com:interface:aximm_rtl:1.0 M_AXI]
    set_property -dict [list CONFIG.PROTOCOL {AXI4LITE} CONFIG.DATA_WIDTH {32} CONFIG.ADDR_WIDTH {32} \
        CONFIG.FREQ_HZ $hz] $m_axi
    set clk_o [create_bd_port -dir O -type clk FCLK]
    set_property -dict [list CONFIG.ASSOCIATED_BUSIF {M_AXI} CONFIG.FREQ_HZ $hz] $clk_o
    set rst_o [create_bd_port -dir O -type rst ARESETN]

    set clk [get_bd_pins $ps/FCLK_CLK0]
    connect_bd_net $clk [get_bd_pins $ps/M_AXI_GP0_ACLK] [get_bd_pins $psr/slowest_sync_clk] \
        [get_bd_pins $sc/aclk] $clk_o
    connect_bd_net [get_bd_pins $ps/FCLK_RESET0_N] [get_bd_pins $psr/ext_reset_in]
    connect_bd_net [get_bd_pins $psr/peripheral_aresetn] [get_bd_pins $sc/aresetn] $rst_o
    connect_bd_intf_net [get_bd_intf_pins $ps/M_AXI_GP0] [get_bd_intf_pins $sc/S00_AXI]
    connect_bd_intf_net [get_bd_intf_pins $sc/M00_AXI] $m_axi

    assign_bd_address -target_address_space /ps7_0/Data [get_bd_addr_segs M_AXI/Reg] \
        -offset 0x40000000 -range 4K
    validate_bd_design
    save_bd_design
    return [get_files magpie_ps.bd]
}

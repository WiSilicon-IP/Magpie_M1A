# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import os
from pathlib import Path
RTL=Path(os.environ['MAGPIE_ROOT'])/'rtl'
def _read(p): return p.read_text()
def test_core_has_mem_stall_input_and_freeze_gating():
    text = _read(RTL / "core.v")
    # input + OR into the stall network
    assert "input             mem_stall," in text
    assert "any_stall   = stall | fetch_stall | warmup | redirect_warmup | mem_stall;" in text
    # hold-in-place (not bubble) for the two downstream pipeline registers
    assert "end else if (mem_stall) begin" in text
    # commit side-effects suppressed during a memory wait
    for needle in [
        "assign rfu_we      = ex_wb_valid_r && ex_wb_rd_we_r && !ex_wb_illegal_r &&",
        "!wb_take_irq && !wb_take_data_trap && !wb_take_trigger && !mem_stall;",
        "assign wb_instr_retired = ex_wb_valid_r && !wb_take_irq && !wb_take_data_trap &&",
        "!wb_take_sync_trap && !wb_take_trigger && !mem_stall;",
        "assign wb_csr_we      = ex_wb_csr_we_r && ex_wb_valid_r && !wb_take_irq &&",
        "!wb_take_trigger && !ex_wb_illegal_r && !mem_stall;",
            "assign wb_trap_enter        = (wb_take_irq || wb_take_data_trap || wb_take_sync_trap) && !mem_stall;",
        "assign bp_upd_valid  = ex_mem_bp_upd_valid_r && !mem_stall && !ex_mem_trigger_hit_r;",
        "&& !stall && !pc_redirect && !mem_stall;",  # ras_push
        "if (mem_stall) begin\n            // ADR-0005 freeze: no PC redirect",
    ]:
        assert needle in text, f"missing freeze gating: {needle!r}"

def test_core_misalign_trap_is_present_and_gates_bus_request():
    text = _read(RTL / "core.v")
    assert "wire wb_take_data_trap = ex_wb_valid_r && ex_wb_is_misaligned_r;" in text
    # a misaligned access never drives a bus request
    assert "!pc_redirect && !debug_mode && !ex_mem_is_misaligned_r &&" in text

def test_wrapper_valid_ready_contract_and_boot_prime():
    text = _read(RTL / "cpu_m1_top.v")
    for needle in ["ibus_req", "ibus_ready", "dbus_req", "dbus_ready", "dbus_wstrb",
                   "wire mem_stall = ((i_busy | d_busy) | ~primed) & resetn;",
                   "wire i_fire = core_i_mem_en & ~i_busy & ~mem_stall;",
                   "i_boot ? (resetn ? reset_pc_q : reset_pc)"]:
        assert needle in text, f"missing wrapper contract: {needle!r}"

if __name__ == '__main__':
 for name,fn in sorted(list(globals().items())):
  if name.startswith('test_'): fn()
 print('PASS: structural gate')

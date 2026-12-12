# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import os
import subprocess
from pathlib import Path
RTL_DIR = Path(os.environ['MAGPIE_ROOT']) / 'rtl'
def _read(path): return path.read_text()
def test_ifu_supports_rv32c_pc_increment_and_priority():
    text = _read(RTL_DIR / "ifu.v")
    assert "input             is_16bit" in text
    assert "wire [31:0] pc_inc = is_16bit ? 32'd2 : 32'd4;" in text
    for required in [
        "pc_redirect          ? redirect_target",
        "pc_stall             ? pc_reg",
        "ras_predict_ret      ? ras_predict_target",
        "bp_predict_taken     ? bp_predict_target",
        "pc_reg + pc_inc",
    ]:
        assert required in text

def test_core_has_prefetch_residue_and_cross_boundary_paths():
    text = _read(RTL_DIR / "core.v")
    for required in [
        "reg [15:0]  residue",
        "reg         cross_assemble",
        "wire        at_cross_boundary",
        "wire        upcoming_cross",
        "wire        fetch_stall = at_cross_boundary",
        "cross_assemble  ? {cur_half_lo, residue}",
        "upcoming_cross    ? (if_pc + 32'd4)",
        "at_cross_boundary ? (if_pc + 32'd2)",
        "cross_assemble <= 1'b1;",
        "residue        <= cur_half_hi;",
    ]:
        assert required in text

def test_cdec_covers_required_rv32c_quadrants_and_illegal_cases():
    text = _read(RTL_DIR / "cdec.v")
    for required in [
        "module cdec",
        "2'b00: case (funct3)",
        "2'b01: case (funct3)",
        "2'b10: case (funct3)",
        "C.ADDI4SPN",
        "C.LW",
        "C.SW",
        "C.JAL",
        "C.J",
        "C.BEQZ",
        "C.BNEZ",
        "C.LWSP",
        "C.SWSP",
        "C.EBREAK",
        "illegal = 1'b1",
    ]:
        assert required in text

if __name__ == '__main__':
 for name, func in sorted(list(globals().items())):
  if name.startswith('test_'): func()
 files=subprocess.check_output(['bash',str(RTL_DIR.parent/'dv/cpu/regress/legacy/rtl_files.sh')],text=True)
 for name in ('ifu.v','cdec.v','ras.v','bp.v','core.v'): assert str(RTL_DIR/name) in files
 text=Path('firmware.disasm').read_text()
 for x in ('0001','\tnop','4281','\tli','jal','mret'): assert x in text, x
 print('PASS: fetch structural and firmware checks')

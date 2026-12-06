#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Formal cover trace (fv_core, yosys-smtbmc VCD) -> per-cycle input vectors for tb_xreplay.v.

  vcd2vec.py <trace.vcd> <out.hex>

One line per rising clock edge, 128-bit hex, fields (MSB first):
  pad(6) resetn(1) mem_stall(1) i_mem_rdata(32) d_mem_rdata(32) irq_external_pulse(1) mtip(1) msip(1)
  meip(1) dm_halt_req(1) dm_resume_req(1) dm_acc_en(1) dm_acc_write(1) dm_acc_regno(16) dm_acc_wdata(32)
Values are the ones visible at the rising edge (what the core samples there).
"""
import sys

FIELDS = [("init", 1), ("mem_stall", 1), ("i_mem_rdata", 32), ("d_mem_rdata", 32), ("irq_external_pulse", 1),
          ("mtip", 1), ("msip", 1), ("meip", 1), ("dm_halt_req", 1), ("dm_resume_req", 1), ("dm_acc_en", 1),
          ("dm_acc_write", 1), ("dm_acc_regno", 16), ("dm_acc_wdata", 32)]

def main():
    vcd, out = sys.argv[1], sys.argv[2]
    ids, depth, val = {}, 0, {}
    lines = open(vcd).read().splitlines()
    i = 0
    for i, l in enumerate(lines):
        t = l.split()
        if not t: continue
        if t[0] == "$scope": depth += 1
        elif t[0] == "$upscope": depth -= 1
        elif t[0] == "$var" and depth == 1:
            name = t[4]
            if name == "clk" or name in dict(FIELDS): ids.setdefault(t[3], name)
        elif t[0] == "$enddefinitions": break
    names = {n: 0 for n, _ in FIELDS}; names["clk"] = 0
    vec, prev_clk, pending = [], 0, None
    def snap():
        v = 0
        for n, w in FIELDS:
            x = names[n] & ((1 << w) - 1)
            if n == "init": x = 0 if x else 1          # resetn = !init
            v = (v << w) | x
        return v
    for l in lines[i + 1:]:
        if not l: continue
        if l[0] == "#":
            if pending is not None: vec.append(pending); pending = None
            continue
        if l[0] in "bB":
            bits, ident = l[1:].split()
        else:
            bits, ident = l[0], l[1:]
        if ident not in ids: continue
        n = ids[ident]
        try: v = int(bits.replace("x", "0").replace("z", "0"), 2)
        except ValueError: v = 0
        names[n] = v
        if n == "clk":
            if v == 1 and prev_clk == 0: pending = "edge"
            prev_clk = v
        if pending == "edge" or isinstance(pending, int): pending = "edge"
    # second pass is simpler: re-scan collecting a snapshot at the end of every timestamp that had a rising edge
    names = {n: 0 for n, _ in FIELDS}; names["clk"] = 0
    prev_clk, rose = 0, False
    vec = []
    for l in lines[i + 1:]:
        if not l: continue
        if l[0] == "#":
            if rose: vec.append(snap()); rose = False
            continue
        if l[0] in "bB": bits, ident = l[1:].split()
        else: bits, ident = l[0], l[1:]
        if ident not in ids: continue
        n = ids[ident]
        try: v = int(bits.replace("x", "0").replace("z", "0"), 2)
        except ValueError: v = 0
        names[n] = v
        if n == "clk":
            if v == 1 and prev_clk == 0: rose = True
            prev_clk = v
    if rose: vec.append(snap())
    if not vec:     # traces without clock toggles: one step per timestamp
        sys.exit(f"{vcd}: no rising clock edge found")
    with open(out, "w") as f:
        for v in vec: f.write(f"{v:032x}\n")
    print(len(vec))

if __name__ == "__main__":
    main()

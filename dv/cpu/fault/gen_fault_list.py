#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Flip-flop population of cpu_m1_top from a mapped (hierarchical) gate netlist.

  gen_fault_list.py <mapped.v> -o flops.json [--top cpu_m1_top]

Walks the module hierarchy from --top, collects every sequential cell instance and maps
the DC register name back to the RTL variable:
    pc_reg_5_            -> pc[5]
    regs_reg_3__17_      -> regs[3][17]
    valid0_reg_12_       -> valid0[12]          (1-bit array element)
    ex_mem_valid_r_reg   -> ex_mem_valid_r
Output JSON: {"top":..., "flops": N, "regs": [{"path": "u_core.u_rfu.regs", "dims": 2,
              "bits": [[3,17], ...], "unit": "rfu"}, ...]}
The SEU campaign samples uniformly over flops (one entry per bit), i.e. weighted by the
real flop count of each block, which is what an FMEDA uses.
"""
import argparse, collections, json, re, sys

SEQ = re.compile(r"^(S?DF|EDF|SDFC|DFC|DFS|DFKC|SEDF|SDFN|DFN|SDFKC|SDFQ|DFQ)", re.I)
INST = re.compile(r"^\s*([A-Za-z_][\w$]*)\s+(\\\S+|[A-Za-z_][\w$]*)\s*\(", re.M)

def parse(path):
    mods = {}; cur = None; body = []
    for line in open(path, errors="replace"):
        m = re.match(r"\s*module\s+(\S+)", line)
        if m:
            cur = m.group(1); body = []; continue
        if re.match(r"\s*endmodule", line):
            mods[cur] = "".join(body); cur = None; continue
        if cur: body.append(line)
    return mods

def rtl_name(inst):
    inst = inst.lstrip("\\").strip()
    inst = inst.replace("/", ".")
    m = re.match(r"^(.*)_reg((?:_\d+_)*)$", inst)
    if not m: return None, ()
    base = m.group(1); idx = tuple(int(x) for x in re.findall(r"_(\d+)_", m.group(2)))
    return base, idx

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("netlist"); ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--top", default="cpu_m1_top")
    a = ap.parse_args()
    mods = parse(a.netlist)
    if a.top not in mods: sys.exit(f"top {a.top} not in netlist")
    regs = collections.OrderedDict(); skipped = collections.Counter()

    def walk(mod, prefix, depth=0):
        for cell, inst in INST.findall(mods[mod]):
            if cell in ("module", "input", "output", "wire", "assign", "inout"): continue
            iname = inst.lstrip("\\").strip()
            if cell in mods:
                if cell.startswith("SNPS_CLOCK_GATE"): continue
                walk(cell, prefix + iname.replace("/", ".") + ".", depth + 1)
            elif SEQ.match(cell):
                base, idx = rtl_name(iname)
                if base is None: skipped[cell] += 1; continue
                key = prefix + base
                r = regs.setdefault(key, {"path": key, "bits": []})
                r["bits"].append(list(idx))
    walk(a.top, "")
    out = []
    for r in regs.values():
        dims = {len(b) for b in r["bits"]}
        if len(dims) != 1: continue
        r["dims"] = dims.pop()
        parts = r["path"].split(".")
        r["unit"] = parts[-2] if len(parts) > 1 else "top"
        out.append(r)
    n = sum(len(r["bits"]) for r in out)
    json.dump({"top": a.top, "netlist": a.netlist, "flops": n, "regs": out, "unmapped": dict(skipped)},
              open(a.out, "w"), indent=0)
    by = collections.Counter()
    for r in out: by[r["unit"]] += len(r["bits"])
    print(f"{n} flops in {len(out)} registers; unmapped cells {sum(skipped.values())}")
    for u, c in by.most_common(): print(f"  {u:12s} {c}")

if __name__ == "__main__":
    main()

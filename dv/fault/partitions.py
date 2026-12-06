#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""FI partitions of magpie_soc_top (safety plan SP-01 §5.1 / §6, ASIL B work).

  partitions.py <soc_flops.json> -o soc_partitions.json

Input: gen_fault_list.py --top magpie_soc_top on the safety-configuration netlist
(LOCKSTEP=1, MEM_ECC=1, FLASH_XIP=1). DC flattens generate-block names into the instance name
(g_lockstep_u_lockstep, g_regslv_3__u_a2r, g_ch_0__u_ch); norm() turns them back into RTL scopes
(g_lockstep.u_lockstep, g_regslv[3].u_a2r, g_ch[0].u_ch). Each register is assigned to the first
matching partition. Partition fields:
  sm   : True if the partition is (part of) a safety mechanism -> a no-effect, undetected fault is
         counted as latent, not safe
  hsr  : hardware safety requirement ids (lane/safety hsr.yaml, "HSR: HSR-<blk>-NN") the partition's
         results are evidence for
"""
import argparse, collections, json, re

PARTS = [
    # name, regex on the RTL path (relative to magpie_soc_top), sm, hsr, note
    ("CPU-BP",     r"^u_cpu\.u_core\.u_bp\.",                         False, ["HSR-CPU-02"], "branch predictor (outside the sphere of replication, hint only)"),
    ("CPU-RF",     r"^u_cpu\.u_core\.u_rfu\.",                        False, ["HSR-CPU-01"], "register file"),
    ("CPU-CSR",    r"^u_cpu\.u_core\.(u_csr|u_trigger)\.",            False, ["HSR-CPU-01", "HSR-CPU-07"], "CSR, PMP, trigger"),
    ("CPU-EX",     r"^u_cpu\.u_core\.(u_mul|u_div)\.|^u_cpu\.u_core\.(ex_mem_|amo_|md_)", False, ["HSR-CPU-01"], "EX/MEM stage, MUL/DIV, AMO"),
    ("CPU-WB",     r"^u_cpu\.u_core\.ex_wb_",                         False, ["HSR-CPU-01"], "WB stage"),
    ("CPU-IF",     r"^u_cpu\.",                                       False, ["HSR-CPU-01"], "IF/ID, RAS, pipeline control, cpu_m1_top bus registers"),
    ("LS-SHADOW",  r"^g_lockstep\.u_lockstep\.u_shadow\.",            True,  ["HSR-CPU-01", "HSR-CPU-04"], "shadow core (safety mechanism)"),
    ("LS-CMP",     r"^g_lockstep\.u_lockstep\.",                      True,  ["HSR-CPU-01", "HSR-CPU-04"], "input/output delay lines, comparator, error flags"),
    ("ECC",        r"^g_tmem\.",                                      True,  ["HSR-MEM-01", "HSR-MEM-02", "HSR-MEM-04", "HSR-MEM-06"], "SEC-DED encoder / syndrome / fix pipeline, write FSM"),
    ("XIP",        r"^g_xip\.",                                       False, ["HSR-XIP-03", "HSR-XIP-04"], "QSPI XIP controller"),
    ("TIMER",      r"^u_timer\.",                                     False, ["HSR-TMR-01", "HSR-TMR-02"], "APB timer"),
    ("GPIO",       r"^u_gpio\.",                                      False, ["HSR-GPIO-01", "HSR-GPIO-02", "HSR-GPIO-03"], "APB GPIO"),
    ("WDT",        r"^u_wdt\.|^wdt_pending",                                       True,  ["HSR-WDT-01", "HSR-WDT-05", "HSR-WDT-07"], "watchdog (safety mechanism)"),
    ("IRQ",        r"^u_(plic|clint)\.|^(meip|mtip|msip)_q",                              False, [], "PLIC, CLINT (no HSR yet; DFA: interrupt cross-check)"),
    ("SYS",        r"^u_(sysctl|rstgen|cpu_icg)\.|^(por_|safety|rst)", True, ["HSR-SYS-01", "HSR-SYS-02", "HSR-SYS-03", "HSR-SYS-06"], "SYSCTL, reset generator, safety flags"),
    ("DBG",        r"^u_dtm\.|^dbg_halt_q",                                       False, ["HSR-DBG-01", "HSR-DBG-03"], "JTAG DTM, debug module"),
    ("BUS",        r"^(u_xbar|u_apb|u_axil|g_regslv|u_axi|d_|i_|u_fast|sb_)",  False, ["HSR-BUS-01", "HSR-BUS-02", "HSR-BUS-03", "HSR-BUS-04", "HSR-BUS-06"], "AXI crossbar, AXI->APB, AXI->register bridges, SoC bus registers"),
    ("QM-PERIPH",  r"^u_(uart|spi|i2c|can)\.",                        False, [], "UART/SPI/I2C/CAN: outside the SEooC scope (QM, FFI argument only); not sampled"),
]

def norm_seg(s):
    # g_regslv_3__u_a2r -> g_regslv[3].u_a2r ; g_lockstep_u_lockstep -> g_lockstep.u_lockstep
    m = re.match(r"^(g_[a-z0-9]+?)_(\d+)__(.+)$", s)
    if m: return f"{m.group(1)}[{m.group(2)}].{norm_seg(m.group(3))}"
    m = re.match(r"^(g_[a-z0-9]+?)_(u_.+)$", s)
    if m: return f"{m.group(1)}.{norm_seg(m.group(2))}"
    return s

def norm(path):
    return ".".join(norm_seg(s) for s in path.split("."))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("flops"); ap.add_argument("-o", required=True)
    a = ap.parse_args()
    d = json.load(open(a.flops))
    out = collections.OrderedDict((p[0], {"name": p[0], "sm": p[2], "hsr": p[3], "note": p[4], "regs": [], "flops": 0}) for p in PARTS)
    other = []
    for r in d["regs"]:
        r = dict(r); r["path"] = norm(r["path"])
        for name, rx, *_ in PARTS:
            if re.search(rx, r["path"]):
                out[name]["regs"].append(r); out[name]["flops"] += len(r["bits"]); break
        else:
            other.append(r["path"])
    json.dump({"netlist": d.get("netlist"), "flops": d["flops"], "partitions": list(out.values()), "unassigned": other},
              open(a.o, "w"), indent=0)
    for p in out.values(): print(f"{p['name']:10s} {p['flops']:6d} flops {len(p['regs']):4d} regs  sm={p['sm']}")
    print("unassigned:", len(other), other[:20])

if __name__ == "__main__":
    main()

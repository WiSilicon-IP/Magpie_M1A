#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
"""Run the legacy manifest with the RV32A ports enabled."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import importlib.util
import json
import os
import subprocess
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import run as base

HERE, ROOT, LEGACY = base.HERE, base.ROOT, base.LEGACY
sys.path.insert(0, str(ROOT / "dv/cpu/regress"))
from spike_commit import compare_commits, parse_dut_commits, parse_spike_commits

ATOMIC = {
    "amo_resv": "LR、同一 word 的 store、SC 失敗及記憶體保留值。",
    "tgl_amo_addr": "LR/SC 與 AMOADD 掃描 30 個 word address bits。",
    "mem2_atomic": "原 LR/SC 與 AMO 自檢，並檢查 OBI grant denial。",
    "rv32a_directed": "原 RV32A 自檢，AMO read beat 觸發 IRQ。",
    "pmp_lr_errata": "沿用 TOR/CSR 與 misaligned LR/SC/AMO，另驗 LR read permission。",
}
PMP_NAMES = {"cnd_e_pmp_fetch", "mem2_pmp", "pmp_directed"}


def build(call, rtl, pmp=0, bus=0, reset_pc=0):
    top = "tb_legacy_rv32a"
    call(["vcs", "-full64", "-sverilog", "-timescale=1ns/1ps", "+vcs+lic+wait",
          f"+incdir+{rtl[0].parent}", "-top", top, f"-pvalue+{top}.PMP_ENTRIES={pmp}",
          f"-pvalue+{top}.BUS_ERR_EN={bus}", f"-pvalue+{top}.RESET_PC={reset_pc}", "-o", "simv",
          *rtl, HERE / f"{top}.sv"], "a_build.log")


def firmware(call, source, linker="-Ttext=0"):
    call(["riscv64-unknown-elf-gcc", "-march=rv32imac_zicsr_zifencei", "-mabi=ilp32",
          "-nostdlib", "-nostartfiles", "-Wl,--no-relax", f"-Wl,{linker}",
          "-o", "firmware.elf", source], "a_gcc.log")
    call(["riscv64-unknown-elf-objcopy", "-O", "verilog", "--verilog-data-width=4",
          "firmware.elf", "firmware.hex"], "a_hex.log")
    call(["riscv64-unknown-elf-objdump", "-d", "firmware.elf"], "firmware.disasm")


def sim(work, call, *flags):
    call([work / "simv", "+vcs+lic+wait", *flags], "a_sim.log")
    base.check("PASS: legacy RV32A" in (work / "a_sim.log").read_text(), "missing AMO bench completion")
    return [line.split() for line in (work / "events.trace").read_text().splitlines()]


def traps(events):
    return [tuple(int(field, 16) for field in e[1:4]) for e in events if e[0] == "TRAP"]


def check_no_fault_access(work, events, expected):
    base.check(traps(events) == expected, f"trap PC/cause/mtval {traps(events)}, expected {expected}")
    denied = {pc for pc, cause, _ in expected if cause != 1}
    base.check(not any(int(e[1], 16) in denied for e in events if e[0] == "DATA"),
               "faulting instruction issued a data request")
    base.check(not any(row["pc"] in denied for row in parse_dut_commits(work / "dut_commit.trace")),
               "faulting instruction retired")


def pmp_original(name, work, call, rtl):
    source = LEGACY / name
    build(call, rtl, pmp=8)
    firmware(call, source / "firmware.S", f"-T,{source / 'firmware.lds'}")
    syms = base.symbols(work, call, "firmware.elf")
    events = sim(work, call)
    cross = syms["cross_fault"]
    expected = [(syms[pc], cause, syms[addr]) for pc, cause, addr in (
        ("faulting_load", 5, "deny_load_word"), ("faulting_tor_load", 5, "tor_word"),
        ("faulting_store", 7, "napot_pair"), ("faulting_amo", 7, "napot_pair"))]
    if name != "pmp_directed":
        expected.append((syms["after_amo_read_fault"] - 4, 7, syms["deny_load_word"]))
    expected.append((cross, 1, cross + 2))
    if name != "pmp_directed":
        expected.append((cross + 2, 1, cross + 2))
    check_no_fault_access(work, events, expected)


def bus_errors(work, call, rtl):
    build(call, rtl, bus=1)
    firmware(call, LEGACY / "bus_err/prog_a.S")
    sym = base.symbols(work, call, "firmware.elf")
    for delay in (0, 1, 3):
        events = sim(work, call, "+bus_errors", f"+delay={delay}", f"+stop_pc={sym['done']:x}")
        expected = [(sym[label], cause, address) for label, cause, address in
                    (("a1", 5, 0x300), ("a2", 7, 0x300), ("a3", 7, 0x310), ("a4", 7, 0x310))]
        base.check(traps(events) == expected, f"AMO bus error traces {traps(events)} != {expected}")
        base.check([e[-1] for e in events if e[0] == "TRAP"] == ["1", "0", "1", "1"],
                   "AMO read error must trap in X, other errors in W")
        bad_stores = [int(e[1], 16) for e in events if e[0] == "DATA" and e[3:] == ["1", "1"]]
        base.check(bad_stores == [sym["a3"], sym["a4"]], "unexpected rejected write beats")
        commits = parse_dut_commits(work / "dut_commit.trace")
        base.check(not any(c["pc"] in {pc for pc, _, _ in expected} for c in commits),
                   "faulting AMO instruction retired")
        regs = {c["rd"]: c["wdata"] for c in commits if c["rd"]}
        wanted = {3: 0x7f, 4: 0, 10: 4, 11: 5, 12: sym["a1"], 13: 0x300,
                  14: 7, 15: 0x300, 16: 7, 17: 0x310, 18: 7, 19: sym["a4"],
                  21: 0x13, 22: 0x55, 23: 0x600dbeef, 25: 0x600dbef4}
        base.check(all(regs.get(reg) == value for reg, value in wanted.items()), f"AMO register signature {regs}")
        for artifact in ("events.trace", "dut_commit.trace", "a_sim.log"):
            (work / artifact).rename(work / f"{delay}_{artifact}")


def pmp_errata(work, call, rtl):
    spec = importlib.util.spec_from_file_location("v1_pmp_lr_errata", LEGACY / "pmp_lr_errata/directed.py")
    original = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "dv/cpu/regress/riscvdv"))
    spec.loader.exec_module(original)
    for entries in (4, 8):
        build(call, rtl, pmp=entries, reset_pc=0x1000)
        cases = ["tor_lock", "lock", "reserved", "cfg_ones", "cfg_word1",
                 "lr_misaligned", "sc_misaligned", "amo_misaligned", "lr_permission"]
        if entries == 8:
            cases.append("tor_cross")
        for case in cases:
            prefix = f"{entries}_{case}"
            asm = work / f"{prefix}.S"
            if case == "lr_permission":
                body = """li x10, 0x1800
li x5, 0x600
csrw pmpaddr0, x5
addi x5, x5, 1
csrw pmpaddr1, x5
li x5, 0x9091
csrw pmpcfg0, x5
lr.w x11, (x10)
addi x10, x10, 4
la x20, 1f
lr_denied: lr.w x12, (x10)
1: nop
"""
            else:
                body = original.body(case)
            asm.write_text(".option norvc\n.text\n.globl _start\n_start:\nla x5, handler\ncsrw mtvec,x5\n"
                           + body + "\n.globl done\ndone: la x5,tohost\nli x6,1\nsw x6,0(x5)\n2: j 2b\n"
                           ".balign 16\nhandler:\ncsrr x21,mcause\ncsrr x22,mtval\ncsrw mepc,x20\nmret\n"
                           ".data\n.balign 8\n.globl tohost\ntohost: .dword 0\n")
            firmware(call, asm, f"-T,{ROOT / 'dv/cpu/regress/riscvdv/firmware.lds'}")
            sym = base.symbols(work, call, "firmware.elf")
            events = sim(work, call, f"+stop_pc={sym['done']:x}")
            if case == "lr_permission":
                check_no_fault_access(work, events, [(sym["lr_denied"], 5, 0x1804)])
                base.check(any(e[0] == "DATA" and int(e[2], 16) == 0x1800 for e in events),
                           "read-only PMP rule did not permit LR")
            elif case.endswith("misaligned"):
                cause = 4 if case.startswith("lr") else 6
                actual = traps(events)
                base.check(len(actual) == 1 and actual[0][1:] == (cause, 0x1001), f"misaligned trap: {actual}")
                check_no_fault_access(work, events, actual)
            else:
                base.check(not traps(events), f"unexpected PMP CSR trap: {traps(events)}")
            dut = parse_dut_commits(work / "dut_commit.trace")
            call(["spike", f"--pmpregions={entries}", "--isa=rv32imac_zicsr_zifencei",
                  "--priv=m", "--disable-dtb", "-m0x1000:0x40000", "--pc=0x1000",
                  "--log-commits", "-l", "--log=spike.log", "--instructions=10000", "firmware.elf"], "a_spike.log")
            expected = parse_spike_commits(work / "spike.log", limit=len(dut), pc_base=0,
                                           stop_instrs=set(), normalize_wdata_base=False)
            ok, message = compare_commits(dut, expected, label=prefix)
            for artifact in ("events.trace", "dut_commit.trace", "spike.log", "firmware.disasm", "firmware.elf", "firmware.hex"):
                (work / artifact).rename(work / f"{prefix}_{artifact}")
            base.check(ok, message)
    try:
        call(["vcs", "-full64", "-sverilog", "+vcs+lic+wait", f"+incdir+{rtl[0].parent}",
              "-top", "csr", "-pvalue+csr.PMP_ENTRIES=3",
              "-o", "invalid_simv", rtl[0].parent / "csr.v"], "invalid_build.log")
    except subprocess.CalledProcessError:
        base.check("PMP_ENTRIES must be 0, 4 or 8" in (work / "invalid_build.log").read_text(),
                   "invalid PMP count failed with an unrelated error")
    else:
        raise ValueError("PMP_ENTRIES=3 elaborated")


def atomic(name, work, call, rtl):
    source = LEGACY / name
    build(call, rtl)
    asm = source / "firmware.S"
    flags = []
    if name == "rv32a_directed":
        # Move IRQ enabling ahead of the marked AMO. The original firmware
        # enabled it after the AMO, relying on the v1.x pending latch.
        text = asm.read_text()
        before = "    amoadd.w t3, t2, (s0)\n    csrr t4, mstatus"
        base.check(text.count(before) == 1, "legacy IRQ sequence changed")
        text = text.replace(before, "    csrr t4, mstatus")
        text = text.replace("irq_resume:", "irq_amo:\n    amoadd.w t3, t2, (s0)\nirq_resume:")
        asm = work / "rv32a_irq.S"
        asm.write_text(text)
    firmware(call, asm, f"-T,{source / 'firmware.lds'}")
    if name == "rv32a_directed":
        sym = base.symbols(work, call, "firmware.elf")
        flags += [f"+irq_pc={sym['irq_amo']:x}", "+delay=2"]
    if name == "mem2_atomic":
        flags += ["+stall", "+delay=2"]
    events = sim(work, call, *flags)
    if name == "rv32a_directed":
        interrupts = [(pc, cause) for pc, cause, _ in traps(events) if cause & (1 << 31)]
        base.check(interrupts == [(sym["irq_resume"], 0x8000000b)], f"AMO IRQ boundary {interrupts}")


def execute(name, reason, run, rtl):
    work = run / name
    work.mkdir()
    env = dict(os.environ, WORK=str(work), MAGPIE_ROOT=str(ROOT), TMPDIR=str(work), TMP=str(work), TEMP=str(work), PYTHONDONTWRITEBYTECODE="1")
    with (work / "run.log").open("w") as log:
        def call(args, output=None):
            base.command([HERE / "vcs_env.sh", *args], work, log, env, 300, output)
        try:
            if name not in ATOMIC:
                base.run_case(name, LEGACY / name, work, call, rtl)
            if name in PMP_NAMES:
                pmp_original(name, work, call, rtl)
            elif name == "bus_err":
                bus_errors(work, call, rtl)
            elif name == "pmp_lr_errata":
                pmp_errata(work, call, rtl)
            elif name in ATOMIC:
                atomic(name, work, call, rtl)
            status, message = "PASS", ""
        except Exception as exc:
            status, message = "FAIL", str(exc)
        print(f"LEGACY_TEST {status} {name} {message}", file=log)
    print(status, name, message, flush=True)
    return dict(test=name, status=status, detail=reason, message=message, log=str(work / "run.log"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("-j", "--jobs", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    work = args.work.resolve()
    allowed = (ROOT / ".skill/out/codex/task9", Path.home() / "project/.codex-tmp")
    if not any(work.is_relative_to(parent) and work != parent for parent in allowed):
        parser.error("work must be below task9 or .codex-tmp")
    work.mkdir(parents=True)
    rtl = work / "rtl"
    rtl.mkdir()
    digest = {}
    sources = []
    for line in (base.RTL / "core.f").read_text().splitlines():
        if line.startswith("rtl/"):
            source = base.RTL / Path(line).name
            snapshot = rtl / source.name
            data = source.read_bytes()
            snapshot.write_bytes(data)
            digest[line] = hashlib.sha256(data).hexdigest()
            sources.append(snapshot)
    cases = {}
    for name, category, reason in csv.reader((HERE / "cases.tsv").open(), delimiter="\t"):
        if name in ATOMIC:
            category, reason = "a", ATOMIC[name]
        if name in PMP_NAMES:
            reason = reason.split("AMO 子項")[0] + "另跑原 firmware 的 AMO PMP traps。"
        if name == "bus_err":
            reason = "OBI bus errors，含 LR/SC/AMO 的讀寫 response faults。SoC wrapper 子項仍阻擋。"
        cases[name] = category, reason
    base.check(set(cases) == {p.parent.name for p in LEGACY.glob("*/run.sh")} and len(cases) == 89,
               "legacy manifest differs from the discovered suite")
    names = sorted(args.case or cases)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = {name: pool.submit(execute, name, cases[name][1], work, sources)
                   for name in names if cases[name][0] == "a"}
        rows = [pending[name].result() if name in pending else
                dict(test=name, status="BLOCKED", classification=cases[name][0], detail=cases[name][1])
                for name in names]
    counts = Counter(row["status"] for row in rows)
    (work / "results.json").write_text(json.dumps(dict(counts=counts, tests=rows, rtl_sha256=digest),
                                                 ensure_ascii=False, indent=2) + "\n")
    return int(counts["FAIL"] != 0)


if __name__ == "__main__":
    sys.exit(main())

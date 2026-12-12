#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LEGACY = ROOT / "dv/cpu/regress/legacy"
RTL = ROOT / "rtl"
UNITS = {
    "pmp_napot": ("tb_pmp_napot", "tb_pmp_napot.v", "PASS: NAPOT"),
    "cnd_c_pmp": ("tb_csr_idu_residual_coverage", "tb.v", "PASS:"),
    "cnd_d_pmp_zero": ("tb_csr_idu_residual_coverage", "tb.v", "PASS:"),
    "cnd_g_pmpzero": ("tb_csr_idu_residual_coverage", "tb.v", "PASS:"),
    "cnd_c_csr_idu": ("tb_csr_idu_residual_coverage", "tb.v", "PASS:"),
    "csr_idu_residual": ("tb_csr_idu_residual_coverage", "tb_csr_idu_residual_coverage.v", "PASS:"),
    "pmp_granularity": ("tb_pmp_granularity", "tb_pmp_granularity.v",
                        "LEGACY_TEST PASS pmp_granularity"),
    "mimpid_read": ("tb_mimpid", "tb_mimpid.v", "LEGACY_TEST PASS mimpid_read"),
}
SIGNATURE = {"cnd_f_illegal", "tgl_high_pc"}
PMP_ACCESS = {"cnd_e_pmp_fetch", "mem2_pmp", "pmp_directed"}
PMP_SIGNATURE = PMP_ACCESS | {"cnd_e_ras_pmp", "line_csr_bypass", "tgl_pmp_csr"}
WIDE_RAM = {"p15_core_datapath", "p16_core_if", "p18_core_bpras"}
COUNTS = {"directed_lockstep": 40, "csr_fwd": 164, "muldiv_hazard": 45}
MINIMUM = {"p15_core_datapath": 100, "p16_core_if": 24, "p18_core_bpras": 40}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def command(args, cwd, log, env, timeout, output=None):
    print("$", shlex.join(map(str, args)), file=log, flush=True)
    if output:
        with (cwd / output).open("w") as stream:
            subprocess.run(args, cwd=cwd, env=env, timeout=timeout, check=True,
                           stdout=stream, stderr=log)
    else:
        subprocess.run(args, cwd=cwd, env=env, timeout=timeout, check=True,
                       stdout=log, stderr=subprocess.STDOUT)


def mepc_check(work):
    events = [line.split() for line in (work / "events.trace").read_text().splitlines()]
    traps = [(int(e[2], 16), int(e[3], 16)) for e in events if e[0] == "TRAP"]
    expected = list(zip([0x80, 0x8e, 0x98, 0xa0, 0xa8], [2, 2, 2, 3, 4]))
    check(traps == expected, f"trap PC/cause observed {traps}, expected {expected}")
    stores = {int(e[2], 16): int(e[3], 16) for e in events if e[0] == "STORE" and e[4] == "f"}
    check(stores.get(0x10000200) == 0x82, "mepc mask signature missing or wrong")
    for idx, (pc, cause) in enumerate(expected):
        addr = 0x10000000 + 16 * idx
        check((stores.get(addr), stores.get(addr + 4)) == (pc, cause),
              f"handler mepc/mcause mismatch at event {idx}")


M1A3_UNITS = ["alu", "bmu", "bp_fa", "cdec", "csr", "div", "fetch", "idu", "lsu", "mul", "pmp", "ras", "rfu"]



def symbols(work, call, elf):
    call(["riscv64-unknown-elf-nm", elf], "symbols.log")
    return {fields[2]: int(fields[0], 16)
            for line in (work / "symbols.log").read_text().splitlines()
            if len(fields := line.split()) == 3}


def pmp_check(name, work, call):
    events = [line.split() for line in (work / "events.trace").read_text().splitlines()]
    mtvals = {e[1]: int(e[2], 16) for e in events if e[0] == "MTVAL"}
    traps = [(int(e[2], 16), int(e[3], 16), mtvals[e[1]])
             for e in events if e[0] == "TRAP"]
    expected = []
    if name in PMP_ACCESS:
        sym = symbols(work, call, "firmware.elf")
        cross = sym["cross_fault"]
        expected = [(sym["faulting_load"], 5, sym["deny_load_word"]),
                    (sym["faulting_tor_load"], 5, sym["tor_word"]),
                    (sym["faulting_store"], 7, sym["napot_pair"]),
                    (sym["faulting_misaligned"], 4, sym["deny_load_word"] + 1),
                    (cross, 1, cross + 2), (cross + 2, 1, cross + 2)]
        denied_pcs = {pc for pc, cause, _ in expected if cause in (4, 5, 7)}
        check(not any(int(e[2], 16) in denied_pcs for e in events if e[0] == "DATA"),
              "faulting data instruction issued an OBI request")
    if name == "cnd_e_ras_pmp":
        sym = symbols(work, call, "firmware.elf")
        ret = sym["fault_ret"]
        expected = [(ret, 1, ret)]
        check(any(int(e[2], 16) == ret and int(e[3], 16) == sym["fail"]
                  for e in events if e[0] == "RAS"), "faulting return did not use RAS prediction")
    check(traps == expected, f"PMP trap PC/cause/mtval {traps}, expected {expected}")
    with (work / "dut_commit.trace").open() as stream:
        retired = {int(row["pc"], 16) for row in csv.DictReader(stream)}
    check(not any(pc in retired for pc, _, _ in expected), "PMP-denied instruction retired")

def run_case(name, src, work, call, rtl_sources):
    compile_args = ["vcs", "-full64", "-sverilog", "-timescale=1ns/1ps", "+vcs+lic+wait", f"+incdir+{rtl_sources[0].parent}"]
    compile_args += shlex.split(os.environ.get("LEGACY_VCS_EXTRA", ""))
    if name == "csr_ro_unimpl":
        top = "tb_csr_ro_unimpl"
        for entries in (0, 4, 8):
            sim = f"simv_{entries}"
            call([*compile_args, "-top", top, f"-pvalue+{top}.PMP_ENTRIES={entries}",
                  "-o", sim, *rtl_sources, HERE / f"{top}.sv"], f"build_{entries}.log")
            log = f"sim_{entries}.log"
            call([f"./{sim}", "+vcs+lic+wait"], log)
            check("PASS: 24576 CSR access forms checked" in (work / log).read_text(),
                  f"CSR sweep incomplete for PMP_ENTRIES={entries}")
        return
    if name == "bus_err":
        call(["riscv64-unknown-elf-gcc", "-march=rv32imc_zicsr", "-mabi=ilp32",
              "-nostdlib", "-nostartfiles", "-Wl,-Ttext=0,--no-relax", "-o", "prog.elf", HERE / "bus_err.S"])
        call(["riscv64-unknown-elf-objcopy", "-O", "verilog", "--verilog-data-width=4",
              "prog.elf", "prog.hex"])
        sym = symbols(work, call, "prog.elf")
        flags = [f"+{arg}={sym[label]:x}" for arg, label in
                 zip(("A1", "A2", "A3", "A4", "A_DONE"), ("ld1", "st1", "ld2", "st2", "done"))]
        for enabled, waits in ((1, [(0, 0), (1, 0), (0, 1), (2, 3), (3, 1)]), (0, [(0, 0)])):
            sim = f"simv_{enabled}"
            call([*compile_args, "-top", "tb_bus_err", f"-pvalue+tb_bus_err.EN={enabled}",
                  "-o", sim, *rtl_sources, HERE / "tb_bus_err.sv"], f"build_{enabled}.log")
            for iw, dw in waits:
                suffix = f"{enabled}_{iw}_{dw}"
                log = f"sim_{suffix}.log"
                call([f"./{sim}", "+vcs+lic+wait", f"+IW={iw}", f"+DW={dw}", *flags], log)
                (work / "bus.trace").rename(work / f"bus_{suffix}.trace")
                check(f"LEGACY_TEST PASS bus_err IW={iw} DW={dw} EN={enabled}" in (work / log).read_text(),
                      f"missing bus-error completion in {log}")
        return
    if name in UNITS:
        top, bench, marker = UNITS[name]
        # the v2.0 units keep the v1.x module names (P1.7): the bench is used as written
        (work / bench).write_text((src / bench).read_text())
        call([*compile_args, "-top", top, "-o", "simv", *rtl_sources, work / bench])
        if name == "pmp_granularity":
            (work / "tb_invalid.v").write_text((src / "tb_invalid.v").read_text())
            try:
                call([*compile_args, "-top", "tb_invalid", "-o", "invalid_simv",
                      *rtl_sources, work / "tb_invalid.v"], "invalid_build.log")
            except subprocess.CalledProcessError:
                check("PMP_GRANULARITY must be 0 to 10" in (work / "invalid_build.log").read_text(),
                      "invalid PMP_GRANULARITY compile failed for an unexpected reason")
            else:
                raise ValueError("invalid PMP_GRANULARITY was accepted")
        call(["./simv", "+vcs+lic+wait"], "sim.log")
        text = (work / "sim.log").read_text()
        check(any(line.startswith(marker) for line in text.splitlines()) and "FAIL:" not in text, text)
        return

    def firmware(source, linker, target, *defines):
        march = "rv32imc_zicsr_zifencei"
        if name == "a2_zb_zicond":
            march += "_zba_zbb_zbs_zicond"
        flags = ["-Wl,--no-relax"] if name in SIGNATURE | PMP_SIGNATURE or name == "tgl_imm" else []
        call(["riscv64-unknown-elf-gcc", "-Os", f"-march={march}", "-mabi=ilp32",
              "-nostartfiles", "-nostdlib", "-ffreestanding",
              f"-Wl,-Bstatic,-T,{src / linker},--strip-debug", *flags,
              *defines, "-o", target, src / source])

    def simulate(elf, output, *flags):
        call(["riscv64-unknown-elf-objcopy", "-O", "verilog", "--verilog-data-width=4",
              elf, "firmware.hex"])
        simulate_image(output, *flags)

    def simulate_image(output, *flags):
        mask = "fffff" if name in WIDE_RAM else "fff"
        call(["./simv", "+vcs+lic+wait", f"+word_mask={mask}", *flags], output)
        check("PASS: m1a3 legacy simulation" in (work / output).read_text(),
              f"missing simulation completion marker in {output}")

    define = ["+define+LEGACY_RESET_PC=256"] if name == "mimpid_read_instruction" else []
    if name in PMP_SIGNATURE:
        define += ["-pvalue+tb_legacy.PMP_ENTRIES=8"]
    call([*compile_args, *define, "-top", "tb_legacy", "-o", "simv",
          *rtl_sources, HERE / "tb_legacy.sv"])
    if name == "mimpid_read_instruction":
        (work / "firmware.hex").write_text("@00000040\nf13021f3 0000006f\n")
        simulate_image("sim.log", "+mimpid")
        return

    if name in PMP_SIGNATURE:
        source = HERE / "pmp_access.S" if name in PMP_ACCESS else src / "firmware.S"
        if name == "line_csr_bypass":
            source = HERE / "line_csr_pmp.S"
        defines = ["-DCHECK_LOCK"] if name == "pmp_directed" else []
        firmware(source, "firmware.lds", "firmware.elf", *defines)
        simulate("firmware.elf", "sim.log", "+signature", "+pmp_trace")
        pmp_check(name, work, call)
        return

    firmware("firmware.S", "firmware.lds", "firmware.elf")
    if name in SIGNATURE:
        simulate("firmware.elf", "sim.log", "+signature")
        return
    if name == "bp_ras_cov":
        simulate("firmware.elf", "sim.log", "+bpras", "+max_cycles=900")
        events = [line.split() for line in (work / "events.trace").read_text().splitlines()]
        stores = [(int(e[2], 16), int(e[3], 16), e[4]) for e in events
                  if e[0] == "STORE" and int(e[2], 16) & 0x10000000]
        expected = [(0x10000000 + 4 * i, 0x101 * (i + 1), "f") for i in range(6)]
        check(stores == expected, f"BP/RAS MMIO signature {stores}, expected {expected}")
        return
    if name == "mepc_directed":
        simulate("firmware.elf", "sim.log", "+mepc")
        mepc_check(work)
        return

    firmware("firmware.S", "firmware_spike.lds", "firmware_spike.elf")
    simulate("firmware.elf", "sim.log", f"+min_commits={MINIMUM.get(name, 8)}")
    checker = {"through_trap": "spike_lockstep.py", "muldiv_hazard": "muldiv_hazard.py",
               "stall_xboundary": "spike_lockstep.py"}
    call(["python3.12", src / checker.get(name, "check.py")], "check.log")
    check(any(line.startswith("PASS:") for line in (work / "check.log").read_text().splitlines()),
          "missing checker PASS")
    if name in COUNTS:
        count = len((work / "dut_commit.trace").read_text().splitlines()) - 1
        check(count == COUNTS[name], f"commit count {count}, expected {COUNTS[name]}")
    if name in {"muldiv_hazard", "stall_xboundary"}:
        call(["riscv64-unknown-elf-objdump", "-d", "firmware.elf"], "firmware.disasm")
        call(["python3.12", src / "gate_checks.py"])
    if name == "a2_zb_zicond":
        for file in ("dut_commit.trace", "events.trace"):
            (work / file).rename(work / f"legal_{file}")
        firmware("firmware_illegal.S", "firmware.lds", "illegal.elf")
        simulate("illegal.elf", "illegal_sim.log")
        with (work / "dut_commit.trace").open() as stream:
            writes = {(row["rd"], row["wdata"]) for row in csv.DictReader(stream)}
        check({("27", "00000004"), ("27", "00000006"),
               ("20", "0000000e"), ("22", "0000000e")} <= writes,
              "reserved encoding trap signatures missing")


def execute(name, reason, run, timeout, rtl_sources):
    work = run / name
    work.mkdir()
    env = dict(os.environ, MAGPIE_ROOT=str(ROOT), WORK=str(work),
               TMPDIR=str(work), PYTHONDONTWRITEBYTECODE="1")
    stage = "run.log"
    rc = 0
    with (work / "run.log").open("w") as log:
        def call(args, output=None):
            nonlocal stage
            stage = output or str(args[0])
            command([HERE / "vcs_env.sh", *args], work, log, env, timeout, output)

        try:
            run_case(name, LEGACY / name, work, call, rtl_sources)
        except subprocess.CalledProcessError as error:
            rc = error.returncode
            print(f"{stage}: {error}", file=log)
        except subprocess.TimeoutExpired:
            rc = "timeout"
            print(f"{stage}: timeout", file=log)
        except (OSError, ValueError) as error:
            rc = 1
            print(f"{stage}: {error}", file=log)
        status = "PASS" if rc == 0 else "FAIL"
        if rc and (work / stage).is_file():
            print((work / stage).read_text(errors="replace")[-4000:], file=log)
        print(f"LEGACY_TEST {status} {name}", file=log)
    print(f"{status:4} {name}", flush=True)
    return dict(test=name, status=status, rc=rc, log=str((work / "run.log").relative_to(HERE)),
                classification="a", detail=reason)


def main():
    parser = argparse.ArgumentParser(description="Run the legacy cases ported to m1a3 using VCS.")
    parser.add_argument("-j", "--jobs", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--timeout", type=int, default=300, help="seconds per subprocess")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    cases = {}
    for line in (HERE / "cases.tsv").read_text().splitlines():
        name, category, reason = line.split("\t")
        check(name not in cases and category in "abc", f"invalid case: {line}")
        cases[name] = category, reason
    discovered = {p.parent.name for p in LEGACY.glob("*/run.sh")}
    check(len(discovered) == 89 and cases.keys() == discovered,
          f"manifest mismatch: missing {discovered - cases.keys()}, extra {cases.keys() - discovered}")

    runs = (HERE / "runs").resolve()
    check(runs.is_relative_to(HERE), "run output must be under the harness directory")
    runs.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="vcs-", dir=runs))
    snapshot = run / "rtl"
    snapshot.mkdir()
    sources = []
    digests = {}
    for line in (RTL / "core.f").read_text().splitlines():
        if line.startswith("rtl/"):
            source = ROOT / line
            data = source.read_bytes()
            copy = snapshot / source.name
            copy.write_bytes(data)
            sources.append(copy)
            digests[line] = hashlib.sha256(data).hexdigest()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = {name: pool.submit(execute, name, reason, run, args.timeout, sources)
                   for name, (category, reason) in cases.items() if category == "a"}
        rows = [pending[name].result() if name in pending else
                dict(test=name, status="BLOCKED", rc=None, log=None,
                     classification=category, detail=reason)
                for name, (category, reason) in sorted(cases.items())]
    result = json.dumps(dict(tests=rows, rtl_sha256=digests), indent=2, ensure_ascii=False) + "\n"
    # Publish atomically and retain one independently reproducible work directory per run.
    result_path = HERE / "results.json"
    check(result_path.resolve().is_relative_to(HERE), "result output must be under the harness directory")
    staging = run / "results.json"
    staging.write_text(result)
    staging.replace(result_path)
    return int(any(row["status"] == "FAIL" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())

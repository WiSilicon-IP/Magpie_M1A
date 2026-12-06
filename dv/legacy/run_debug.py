#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
"""Register the debug ports with the unmodified legacy and RV32A runners."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import run as base
import run_rv32a as atomic

HERE, ROOT, LEGACY = base.HERE, base.ROOT, base.LEGACY
FIRMWARE = {"cnd_c_trigger_pipe", "trigger_mmode", "cnd_e_dret", "cnd_g_dret"}
DEBUG = FIRMWARE | {
    "cnd_c_trigger", "cnd_e_amo_trigger", "cnd_e_dual_trigger", "cnd_e_ras_trigger",
    "cnd_e_resume", "cnd_f_debug_irq", "cnd_g_triggerstall", "dbg2_trigger",
    "dbg_abstract", "dbg_cause_priority", "dbg_csr_mmode_illegal", "dbg_ebreak",
    "dbg_step_stepie", "dbg_trigger_slots", "debug_jtag", "debug_mvd", "debug_trigger",
    "fv_amo_halt_trap", "fv_dbg_mret_dpc", "fv_dbg_resume_stall", "line_csr_bypass",
    "wfi_debug_haltreq", "wfi_debug_irq_priority", "wfi_step_nop", "wfi_wake_stall",
}
original = base.run_case


def soc_filelist(filelist, rtl_dir):
    for line in (ROOT / filelist).read_text().splitlines():
        line = line.partition("//")[0].strip()
        if not line:
            continue
        if line.startswith("-f "):
            yield from soc_filelist(line[3:].strip(), rtl_dir)
        elif line.startswith("+incdir+"):
            path = line.removeprefix("+incdir+")
            yield f"+incdir+{rtl_dir if path == 'rtl' else ROOT / path}"
        elif not line.startswith(("+", "-")):
            path = ROOT / line
            snapshot = rtl_dir / path.name
            yield snapshot if line.startswith("rtl/") and snapshot.exists() else path
        else:
            yield line


def debug_case(name, src, work, call, rtl):
    if name not in DEBUG or name == "line_csr_bypass":
        original(name, src, work, call, rtl)
    if name not in DEBUG:
        return
    if name in FIRMWARE:
        atomic.firmware(call, src / "firmware.S", f"-T,{src / 'firmware.lds'}")
    top = "tb_legacy_debug"
    sources = [*rtl, ROOT / "rtl/ibus_pipe2legacy.v"]
    if name == "debug_jtag":
        top = "tb_legacy_debug_jtag"
        (work / "firmware.hex").write_text("12300093\n00000463\n07a00493\n0000006f\n")
        sources = list(soc_filelist("soc/rtl/magpie_soc.f", rtl[0].parent))
        fingerprints = {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in sources if isinstance(path, Path)}
        (work / "soc_sources.json").write_text(json.dumps(fingerprints, indent=2) + "\n")
    call(["vcs", "-full64", "-sverilog", "-timescale=1ns/1ps", "+vcs+lic+wait",
          f"+incdir+{rtl[0].parent}", "-top", top, "-o", "debug_simv",
          *sources, HERE / f"{top}.sv"], "debug_build.log")
    call([work / "debug_simv", "+vcs+lic+wait", f"+case={name}"], "debug_sim.log")
    log = (work / "debug_sim.log").read_text()
    lines = log.splitlines()
    for index, line in enumerate(lines):
        if line.startswith(("Fatal:", "Error:", "FAIL:")):
            raise ValueError(" ".join(lines[index:index + 2]))
    base.check(f"PASS: m1a3 legacy debug {name}" in lines, "missing debug completion marker")


def main():
    options = argparse.ArgumentParser(description=__doc__, add_help=False)
    mode = options.add_mutually_exclusive_group()
    mode.add_argument("--rv32a", action="store_true")
    mode.add_argument("--directed", action="store_true")
    options.add_argument("-j", "--jobs", type=int, choices=(1, 2), default=2)
    args, remaining = options.parse_known_args()

    base.run_case = debug_case
    if args.directed:
        directed = argparse.ArgumentParser(description="Run selected debug cases in sequence.")
        directed.add_argument("work", type=Path)
        directed.add_argument("cases", nargs="+", choices=sorted(DEBUG))
        selected = directed.parse_args(remaining)
        work = selected.work.resolve()
        if not work.is_relative_to(HERE / "runs") or work == HERE / "runs":
            directed.error("work must be a new directory under legacy/runs")
        work.mkdir(parents=True)
        rtl = [base.RTL / Path(line).name for line in (base.RTL / "core.f").read_text().splitlines()
               if line.startswith("rtl/")]
        rows = [base.execute(name, "debug directed", work, 300, rtl) for name in selected.cases]
        return int(any(row["rc"] != 0 for row in rows))

    sys.argv[1:] = [*remaining, "-j", str(args.jobs)]
    return atomic.main() if args.rv32a else base.main()


if __name__ == "__main__":
    sys.exit(main())

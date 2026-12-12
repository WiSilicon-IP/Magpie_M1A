# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
"""RV32A variants of the m1a3 synchronous, stress and IRQ campaigns."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
FLOW = ROOT / "dv/cpu/regress/riscvdv"
sys.path.insert(0, str(FLOW))
import runner
import campaign_irq
from inject_zb import inject_zb

WORK = runner.WORK
GEN = runner.RISCV_DV
TARGET = "m1a_rv32a"
runner.ISA = runner.ISA.replace("rv32imc", "rv32imac", 1)
runner.SPIKE_ISA = runner.SPIKE_ISA.replace("rv32imc", "rv32imac", 1)
ADAPT_ASM = runner.adapt_asm


def replace_once(path, before, after):
    text = path.read_text()
    if text.count(before) != 1:
        raise ValueError(f"{path}: expected one occurrence of {before!r}")
    path.write_text(text.replace(before, after))


def setup(mode):
    runner.run_cmd([sys.executable, str(FLOW / "setup.py")], WORK, WORK / "setup.log")
    pygen = GEN / "pygen/pygen_src"
    target = pygen / "target" / TARGET
    target.mkdir()
    setting = (FLOW / "config/riscv_core_setting.py").read_text()
    (target / "riscv_core_setting.py").write_text(
        setting + "\nsupported_isa.append(riscv_instr_group_t.RV32A)\n")
    shutil.copy2(SCRIPTS / "rv32a_stream.py", pygen)
    utils = pygen / "riscv_utils.py"
    replace_once(utils, "def factory(obj_of):", "from pygen_src.rv32a_stream import M1AAtomicStream\n\ndef factory(obj_of):")
    replace_once(utils, '    objs = {', '    if obj_of in ("m1a_amo", "m1a_lr_sc", "m1a_lr_sc_irq"):\n        return M1AAtomicStream()\n    objs = {')
    # Route every LR/SC through the paired stream. The instruction templates
    # remain available to the stream, but the generic load/store mix excludes them.
    instr = pygen / "isa/riscv_instr.py"
    replace_once(instr, "                cls.instr_category[instr_inst.category.name].append(instr_name)",
                 "                if instr_name not in (riscv_instr_name_t.LR_W, riscv_instr_name_t.SC_W):\n"
                 "                    cls.instr_category[instr_inst.category.name].append(instr_name)")
    rtl = ROOT
    snapshot = WORK / "rtl"
    snapshot.mkdir()
    tokens = [line for line in (rtl / "rtl/core.f").read_text().splitlines()
              if line.startswith("rtl/")]
    for path in tokens:
        shutil.copy2(rtl / path, snapshot)
    tb = "tb_m1a3_riscvdv_irq" if mode == "irq" else "tb_m1a3_riscvdv"
    bench = WORK / f"{tb}.sv"
    shutil.copy2(rtl / "dv" / bench.name, bench)
    if mode == "stress":
        replace_once(bench, "integer max_cycles, seed,",
                     "integer ilat_max, idelay, waits_i = 0, waits_d = 0, deny_d = 0;\n"
                     "    integer max_cycles, seed,")
        replace_once(bench, "        if (resetn && i_req) begin",
                     "        if (resetn && d_req && !d_gnt_r) deny_d++;\n"
                     "        if (resetn && i_req) begin")
        replace_once(bench, "last_i_t = (cyc > last_i_t) ? cyc : last_i_t + 1;",
                     "idelay = cyc + rnd(ilat_max);\n            if (idelay > cyc) waits_i++;\n"
                     "            last_i_t = (idelay > last_i_t) ? idelay : last_i_t + 1;")
        replace_once(bench, "dl = dlat_min + rnd(dlat_max - dlat_min);",
                     "dl = dlat_min + rnd(dlat_max - dlat_min);\n            if (dl > 0) waits_d++;")
        replace_once(bench, '            $fclose(trace_fd); $fclose(trap_trace_fd);',
                     '            $display("RV32A_STRESS deny_d=%0d waits_i=%0d waits_d=%0d", deny_d, waits_i, waits_d);\n'
                     '            $fclose(trace_fd); $fclose(trap_trace_fd);')
        replace_once(bench, "        rng = seed;", '        if (!$value$plusargs("ILAT_MAX=%d", ilat_max)) ilat_max = 0;\n        rng = seed;')
    sim = "simv_irq" if mode == "irq" else "simv"
    runner.run_cmd(["vcs", "-full64", "-sverilog", "-timescale=1ns/1ns", "+vcs+lic+wait",
                    "+incdir+rtl", "-top", tb, f"-pvalue+{tb}.dut.RV32A=1",
                    "-o", sim, *tokens, bench.name], WORK, WORK / "build.log")


def generate(seed, out, _count):
    text = (FLOW / "config/testlist.yaml").read_text()
    lr_sc = "m1a_lr_sc_irq" if MODE == "irq" else "m1a_lr_sc"
    text = re.sub(r"--instr_cnt=\d+", f"--instr_cnt={INSTR_COUNT}", text)
    text = text.replace("    --boot_mode=m", f"    --boot_mode=m\n    --directed_instr_0=m1a_amo,12\n    --directed_instr_1={lr_sc},12")
    testlist = out / "testlist.yaml"
    testlist.write_text(text)
    generated = out / "riscv_dv_out"
    env = dict(os.environ, PATH=f"{WORK / 'bin'}:{os.environ['PATH']}",
               PYTHONPATH=f"{GEN / 'pygen'}:{os.environ.get('PYTHONPATH', '')}")
    runner.run_cmd([sys.executable, str(GEN / "run.py"), "--target", TARGET,
                    "--custom_target", str(GEN / "pygen/pygen_src/target" / TARGET),
                    "--simulator", "pyflow", "--steps", "gen", "--testlist", str(testlist),
                    "--test", "m1_rv32imc_arith", "--iterations", "1", "--seed", str(seed),
                    "--output", str(generated), "--isa", runner.ISA, "--priv", "m",
                    "--mabi", runner.MABI], out, out / "riscvdv_gen.log", env)
    return generated / "asm_test/m1_rv32imc_arith_0.S"


def adapt_streams(source, dest):
    # The shared trap/CSR smoke sequence is inserted after the main label.
    # Put it before the first generated instruction even when main starts
    # with an atomic stream's address setup.
    separated = dest.with_name("main_label.S")
    raw = source.read_text()
    normalized, count = re.subn(r"(?m)^main:[ \t]+(?=\S)", "main:\n                  ", raw)
    if count > 1 or not re.search(r"(?m)^main:$", normalized):
        raise ValueError("expected a single main label")
    separated.write_text(normalized)
    ADAPT_ASM(separated, dest)


def inject_zb_outside_lr_sc(path, *, rot0):
    """Keep the shared Zb snippets and their traps outside LR/SC streams."""
    marker = "# task9-lrsc "
    hidden = False
    shielded = []
    for line in path.read_text().splitlines():
        if "#start m1a_lr_sc" in line.lower():
            hidden = True
        shielded.append(marker + line if hidden else line)
        if "#end m1a_lr_sc" in line.lower():
            hidden = False
    if hidden or not any(line.startswith(marker) for line in shielded):
        raise ValueError("missing or incomplete LR/SC stream markers")
    path.write_text("\n".join(shielded) + "\n")
    inject_zb(path, rot0=rot0)
    path.write_text("".join(line.removeprefix(marker)
                            for line in path.read_text().splitlines(keepends=True)))


def run_seed(seed):
    out = WORK / ("irq_runs" if MODE == "irq" else "runs") / f"seed_{seed}"
    mode, dlat = runner.latency_pair_for_seed(seed)
    row = dict(seed=seed, dlat_mode=mode, dlat=dlat, matched=0, retired=0, divergences=None)
    try:
        if MODE == "irq":
            row = campaign_irq.run_seed(seed)
        else:
            out.mkdir(parents=True)
            source = generate(seed, out, INSTR_COUNT)
            runner.adapt_asm(source, out / "firmware.S")
            inject_zb_outside_lr_sc(out / "firmware.S", rot0=seed % 100)
            retired, matched, rules, ok, message = runner.sim_compare_seed(seed, out, 2_000_000)
            row.update(retired=retired, matched=matched, rule_applications=rules,
                       divergences=int(not ok), status="PASS" if ok else "DIVERGENCE", message=message)
    except Exception as exc:
        row.update(status="ERROR", message=str(exc))
    counts = Counter(AMO=0, LR=0, SC=0, SC_success=0, SC_failure=0)
    trace = out / "dut_commit.trace"
    if trace.is_file():
        for commit in runner.parse_dut_commits(trace):
            opcode = commit["instr"]
            if opcode & 0x7f == 0x2f:
                kind = {2: "LR", 3: "SC"}.get(opcode >> 27, "AMO")
                counts[kind] += 1
                if kind == "SC" and commit["rd"]:
                    counts["SC_failure" if commit["wdata"] else "SC_success"] += 1
    row["executed"] = dict(counts)
    if MODE == "stress":
        row.update(dlat_mode=None, dlat=None)
        sim_log = out / "sim.log"
        if sim_log.is_file():
            observed = re.search(r"RV32A_STRESS deny_d=(\d+) waits_i=(\d+) waits_d=(\d+)", sim_log.read_text())
            if observed:
                row["stress_observed"] = dict(zip(("deny_d", "waits_i", "waits_d"), map(int, observed.groups())))
        if row["status"] == "PASS" and not row.get("stress_observed"):
            row.update(status="ERROR", divergences=None, message="missing stress timing counters")
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(row, indent=2) + "\n")
    return row


def main():
    global MODE, INSTR_COUNT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", choices=("sync", "stress", "irq"), default="sync")
    parser.add_argument("seeds", nargs="?", type=int, default=40)
    parser.add_argument("jobs", nargs="?", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("start", nargs="?", type=int)
    parser.add_argument("--instr-count", type=int, default=4000)
    args = parser.parse_args()
    if args.seeds < 1 or args.instr_count < 1:
        parser.error("seeds and instruction count must be positive")
    INSTR_COUNT = args.instr_count
    MODE = args.mode
    allowed = (ROOT / ".skill/out/codex/task9", Path.home() / "project/.codex-tmp")
    if WORK != Path.cwd() or not any(WORK.is_relative_to(parent) and WORK != parent for parent in allowed):
        parser.error("use run_rv32a_dv.sh with a new directory below task9 or .codex-tmp")
    setup(MODE)
    runner.gen_core = generate
    campaign_irq.inject_zb = inject_zb_outside_lr_sc
    runner.adapt_asm = adapt_streams
    if MODE == "stress":
        # Prepend stress arguments via a VCS launcher because the TB takes
        # the first matching plusarg, including the shared fixed-latency args.
        launcher = WORK / "simv_stress"
        launcher.write_text('#!/usr/bin/env bash\nexec "$(dirname "$0")/simv" +DGNT_DENY=30 +DLAT_MIN=0 +DLAT_MAX=3 +ILAT_MAX=2 "$@"\n')
        launcher.chmod(0o755)
        runner.verilator_bin = lambda: launcher
    start = args.start if args.start is not None else (2026091001 if MODE == "stress" else 2026090001)
    rows = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for row in pool.map(run_seed, range(start, start + args.seeds)):
            rows.append(row)
            print(json.dumps(row), flush=True)
    summary = dict(mode=MODE, instr_count=INSTR_COUNT, seeds=rows, matched=sum(row["matched"] for row in rows),
                   divergences=sum(row["divergences"] or 0 for row in rows),
                   errors=sum(row["status"] == "ERROR" for row in rows),
                   executed={k: sum(row["executed"][k] for row in rows) for k in rows[0]["executed"]})
    summary["rtl_sha256"] = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                             for path in sorted((WORK / "rtl").iterdir())}
    if MODE == "stress":
        summary["stress"] = {"DGNT_DENY": 30, "DLAT_MIN": 0, "DLAT_MAX": 3, "ILAT_MAX": 2}
        summary["stress_observed"] = {key: sum(row.get("stress_observed", {}).get(key, 0) for row in rows)
                                      for key in ("deny_d", "waits_i", "waits_d")}
    if MODE == "irq":
        summary["interrupts"] = {code: sum(row.get("interrupts", {}).get(code, 0) for row in rows)
                                 for code in ("3", "7", "11")}
    summary["coverage_ok"] = (all(summary["executed"][key] for key in ("AMO", "LR", "SC_success", "SC_failure"))
                              and (MODE != "irq" or all(summary["interrupts"].values()))
                              and (MODE != "stress" or all(summary["stress_observed"].values())))
    (WORK / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return int(not summary["coverage_ok"] or any(row["status"] != "PASS" for row in rows))


if __name__ == "__main__":
    sys.exit(main())

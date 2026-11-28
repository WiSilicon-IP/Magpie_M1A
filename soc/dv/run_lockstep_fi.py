#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Lockstep SEU smoke campaign on the SoC testbench (LOCKSTEP=1).

  run_lockstep_fi.py <work> [--runs N] [--seed S] [--jobs J] [--shadow-bp 0|1]

Builds one simv (tb_magpie_soc + lockstep_mon + lockstep_fi), runs N random single-bit
upsets over a few firmware tests and classifies every run:
  detected  : lockstep error raised
  masked    : no error, test result identical to the fault-free run (PASS)
  UNDETECTED: no error but the test failed / timed out   <- must be 0 for core faults
Writes <work>/fi_results.tsv and prints a summary by target group.
"""
import argparse, os, random, subprocess, sys, shutil, collections
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TESTS = {"uart_tx": 12000, "clint": 4600, "plic_level": 20000, "gpio": 3300, "bus_errors": 5900, "wfi_clock": 6200}
GROUP = lambda s: "main core" if s <= 7 else "main predictor" if s <= 11 else "shadow core" if s <= 19 else "delay lines"

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, cwd=ROOT, executable="/bin/bash", **kw)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work"); ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--shadow-bp", type=int, default=0)
    a = ap.parse_args()
    W = os.path.abspath(a.work); os.makedirs(W, exist_ok=True)
    env = "source tools/env/env.sh >/dev/null 2>&1;"
    if sh(f"{env} make -C soc/fw -j8 OUT={W}/fw > {W}/build.log 2>&1").returncode: sys.exit("fw build failed")
    vcs = (f"{env} vcs -full64 -sverilog -timescale=1ns/1ps -f soc/rtl/magpie_soc.f soc/dv/tb_magpie_soc.sv "
           f"ip/periph/apb_spi/dv/spi_bfm.sv ip/periph/apb_i2c/dv/i2c_bfm.sv soc/dv/lockstep_mon.sv soc/dv/lockstep_fi.sv "
           f"-pvalue+tb_magpie_soc.dut.LOCKSTEP=1 -pvalue+tb_magpie_soc.dut.LOCKSTEP_SHADOW_BP={a.shadow_bp} "
           f"-top tb_magpie_soc -top lockstep_mon -top lockstep_fi -Mdir={W}/csrc -o {W}/simv -l {W}/vcs.log > {W}/vcs.stdout 2>&1")
    if sh(vcs).returncode: sys.exit(f"vcs failed, see {W}/vcs.log")
    rnd = random.Random(a.seed)
    runs = []
    for i in range(a.runs):
        t = rnd.choice(list(TESTS))
        runs.append((i, t, rnd.randrange(60, TESTS[t]), rnd.randrange(0, 22), rnd.randrange(0, 256), rnd.randrange(0, 64)))

    def one(r):
        i, t, cyc, sel, bit, idx = r
        d = f"{W}/r{i:04d}"; os.makedirs(d, exist_ok=True)
        shutil.copy(f"{W}/fw/{t}.hex", f"{d}/rom.hex")
        sh(f"{env} cd {d} && {W}/simv +vcs+lic+wait +test={t} +fi_t={cyc} +fi_sel={sel} +fi_bit={bit} +fi_idx={idx} > sim.log 2>&1")
        log = open(f"{d}/sim.log", errors="replace").read()
        err = "LOCKSTEP_ERR" in log
        res = "PASS" if "RESULT PASS" in log else "FAIL" if "RESULT FAIL" in log else "TIMEOUT" if "RESULT TIMEOUT" in log else "NONE"
        inj = "FI_INJECT" in log
        cls = "not_injected" if not inj else "detected" if err else "masked" if res == "PASS" else "UNDETECTED"
        if cls != "UNDETECTED": shutil.rmtree(d, ignore_errors=True)
        return (i, t, cyc, sel, bit, idx, res, int(err), cls)

    with ThreadPoolExecutor(a.jobs) as ex: out = list(ex.map(one, runs))
    with open(f"{W}/fi_results.tsv", "w") as f:
        f.write("run\ttest\tcycle\tsel\tbit\tidx\tresult\terr\tclass\n")
        for o in out: f.write("\t".join(map(str, o)) + "\n")
    tab = collections.defaultdict(collections.Counter)
    for o in out: tab[GROUP(o[3])][o[8]] += 1
    print(f"{'group':16s} {'runs':>5s} {'detected':>9s} {'masked':>7s} {'UNDETECTED':>11s} {'not_inj':>8s}")
    for g in ("main core", "main predictor", "shadow core", "delay lines"):
        c = tab[g]; print(f"{g:16s} {sum(c.values()):5d} {c['detected']:9d} {c['masked']:7d} {c['UNDETECTED']:11d} {c['not_injected']:8d}")
    bad = [o for o in out if o[8] == "UNDETECTED"]
    for o in bad: print("UNDETECTED", o)
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()

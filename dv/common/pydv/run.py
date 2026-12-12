#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""pydv regression runner (cocotb runner API).

    dv/common/pydv/run.sh                                  # all IPs, icarus, default seeds
    dv/common/pydv/run.sh --ip apb_gpio --test gpio_irq --seeds 5
    dv/common/pydv/run.sh --sim verilator --cov            # + Verilator line/toggle coverage
    dv/common/pydv/run.sh --sim vcs --cov                  # VCS (+vcs+lic+wait) + urg
    dv/common/pydv/run.sh --pclken random --scale 4        # stress options for every test
    dv/common/pydv/run.sh --report-only                    # rebuild HTML from out/ results

Output: dv/common/pydv/out/<sim>/  (build/, runs/<ip>/<test>.<seed>/, cov/, report/index.html)
CPU etiquette (shared EDA server): jobs default 2, and every build / sim launch
first calls flow/lib/throttle.wait_for_load() (1-min load < MAGPIE_LOAD_FRAC x
nproc, default 0.70).
"""
import argparse
import concurrent.futures as cf
import datetime
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)


def load_ips():
    import yaml
    with open(os.path.join(HERE, "ips.yaml")) as f:
        return yaml.safe_load(f)


def read_filelist(path):
    srcs, incs = [], []
    with open(os.path.join(ROOT, path)) as f:
        for ln in f:
            ln = ln.split("//")[0].split("#")[0].strip()
            if not ln:
                continue
            if ln.startswith("+incdir+"):
                incs.append(os.path.join(ROOT, ln[8:]))
            elif ln.startswith("-") or ln.startswith("+"):
                continue
            else:
                srcs.append(os.path.join(ROOT, ln))
    return srcs, incs


def discover_tests(ip, cfg):
    if cfg.get("tests"):
        return list(cfg["tests"])
    p = os.path.join(HERE, "tb", cfg.get("tbdir", ip), cfg["module"] + ".py")
    if not os.path.exists(p):
        return []
    txt = open(p).read()
    return re.findall(r"@pyuvm\.test\([^)]*\)\s*\nclass\s+(\w+)", txt) + \
        re.findall(r"@cocotb\.test\([^)]*\)\s*\nasync def\s+(\w+)", txt)


def sim_env(sim):
    env = dict(os.environ)
    env.setdefault("VCS_ARCH_OVERRIDE", "linux")
    env.setdefault("SNPSLMD_QUEUE", "true")
    oss = os.path.expanduser("~/tools/oss")
    env["PATH"] = os.pathsep.join([os.path.join(oss, "iverilog", "bin"),
                                   os.path.join(oss, "verilator", "bin"), env["PATH"]])
    if sim == "verilator":
        env.setdefault("VERILATOR_ROOT", os.path.join(oss, "verilator", "share", "verilator"))
    return env


COV_VCS = "line+cond+fsm+tgl+branch"


def build_args(sim, cov, vdb):
    if sim == "icarus":
        return []
    if sim == "verilator":
        a = ["-Wno-fatal", "-Wno-lint", "-Wno-style", "-Wno-MULTIDRIVEN"]
        return a + (["--coverage-line", "--coverage-toggle"] if cov else [])
    if sim == "vcs":
        a = ["-timescale=1ns/1ps", "+lint=none"]
        return a + (["-cm", COV_VCS, "-cm_dir", vdb] if cov else [])
    raise SystemExit("unknown sim " + sim)


# ----------------------------------------------------------------- workers --
def _build(r, sim, ip, cfg, outdir, cov, waves, always, log):
    srcs, incs = [], []
    for fl in cfg.get("filelists", []):
        s, i = read_filelist(fl)
        srcs += s
        incs += i
    srcs += [os.path.join(ROOT, s) for s in cfg.get("sources", [])]
    bdir = os.path.join(outdir, "build", ip)
    vdb = os.path.join(bdir, "simv.vdb")
    incs += [os.path.join(ROOT, i) for i in cfg.get("includes", [])]
    r.build(sources=srcs, includes=incs, hdl_toplevel=cfg["top"], build_dir=bdir,
            build_args=build_args(sim, cov, vdb) + list((cfg.get("build_args") or {}).get(sim, [])),
            defines=cfg.get("defines") or {}, parameters=cfg.get("params", {}),
            timescale=("1ns", "1ps"), waves=waves, always=always, log_file=log)


def do_build(sim, ip, cfg, outdir, cov, waves):
    os.environ.update(sim_env(sim))
    from cocotb_tools.runner import get_runner
    bdir = os.path.join(outdir, "build", ip)
    r = get_runner(sim)
    log = os.path.join(bdir, "build.log")
    os.makedirs(bdir, exist_ok=True)
    try:
        _build(r, sim, ip, cfg, outdir, cov, waves, True, log)
        return ip, True, log
    except Exception as e:      # noqa: BLE001
        with open(log, "a") as f:
            f.write("\nBUILD FAILED: %r\n" % e)
        return ip, False, log


def do_test(sim, ip, cfg, outdir, test, seed, cov, opts, waves):
    os.environ.update(sim_env(sim))
    from cocotb_tools.runner import get_runner
    bdir = os.path.join(outdir, "build", ip)
    tdir = os.path.join(outdir, "runs", ip, "%s.%d" % (test, seed))
    shutil.rmtree(tdir, ignore_errors=True)
    os.makedirs(tdir)
    covdir = os.path.join(outdir, "cov", ip)
    tbdir = os.path.join(HERE, "tb", cfg.get("tbdir", ip))
    for p in (tbdir, HERE):            # the runner derives PYTHONPATH from sys.path
        if p not in sys.path:
            sys.path.insert(0, p)
    os.environ["PYTHONPATH"] = os.pathsep.join([tbdir, HERE, os.environ.get("PYTHONPATH", "")])
    env = {
        "PYTHONPATH": os.environ["PYTHONPATH"],
        "PYDV_COV_DIR": covdir,
        "PYDV_PCLKEN": opts["pclken"],
        "PYDV_SCALE": str(opts["scale"]),
        "PYDV_IDLE": str(opts["idle"]),
        "COCOTB_LOG_LEVEL": opts.get("log_level", "INFO"),
    }
    env.update({k: str(v) for k, v in (cfg.get("env") or {}).items()})
    env.update(opts.get("env") or {})          # --env KEY=VAL from the command line
    targs = []
    if sim == "vcs":
        targs = ["+vcs+lic+wait"]
        if cov:
            targs += ["-cm", COV_VCS, "-cm_dir", os.path.join(bdir, "simv.vdb"),
                      "-cm_name", "%s_%s_%d" % (ip, test, seed)]
    r = get_runner(sim)
    t0 = time.time()
    log = os.path.join(tdir, "sim.log")
    res = {"ip": ip, "test": test, "seed": seed, "dir": tdir, "log": log}
    try:
        # restores runner state only: the build is up to date so nothing rebuilds
        _build(r, sim, ip, cfg, outdir, cov, waves, False, os.path.join(tdir, "build_chk.log"))
        xmlp = r.test(test_module=cfg["module"], hdl_toplevel=cfg["top"], testcase=test,
                      seed=seed, build_dir=bdir, test_dir=tdir, extra_env=env,
                      test_args=targs, waves=waves, log_file=log,
                      results_xml=os.path.join(tdir, "results.xml"))
        res.update(parse_results(str(xmlp), test))
    except Exception as e:      # noqa: BLE001
        res.update({"status": "ERROR", "msg": repr(e)[:300]})
    res["wall_s"] = round(time.time() - t0, 1)
    return res


def parse_results(path, test):
    try:
        root = ET.parse(path).getroot()
    except Exception as e:      # noqa: BLE001
        return {"status": "ERROR", "msg": "no results.xml: %r" % e}
    for tc in root.iter("testcase"):
        if tc.get("name", "").split(".")[-1] != test and tc.get("name") != test:
            continue
        simt = tc.get("sim_time_ns")
        for tag in ("failure", "error"):
            el = tc.find(tag)
            if el is not None:
                return {"status": "FAIL", "msg": (el.get("message") or el.text or "")[:400],
                        "sim_ns": simt}
        if tc.find("skipped") is not None:
            return {"status": "SKIP", "msg": "", "sim_ns": simt}
        return {"status": "PASS", "msg": "", "sim_ns": simt}
    return {"status": "ERROR", "msg": "test %s not found in results.xml" % test}


# ------------------------------------------------------------- load guard --
sys.path.insert(0, os.path.join(ROOT, "flow", "lib"))
try:                                    # shared EDA-server CPU throttle (flow/lib)
    from throttle import wait_for_load  # noqa: E402
except ImportError:                     # standalone copy of the IP
    def wait_for_load():
        while os.getloadavg()[0] >= 0.7 * (os.cpu_count() or 1):
            time.sleep(10)


# ---------------------------------------------------------------- coverage --
def merge_func_cov(outdir, ips):
    from magpie_dv.cov import merge, score
    out = {}
    for ip in ips:
        files = sorted(glob.glob(os.path.join(outdir, "cov", ip, "*.cov.json")))
        if not files:
            continue
        ds = [json.load(open(f))["groups"] for f in files]
        m = merge(ds)
        sc, tot = score(m)
        out[ip] = {"merged": m, "score": sc, "total": tot, "files": len(files)}
        json.dump(m, open(os.path.join(outdir, "cov", ip, "merged.json"), "w"), indent=1)
    return out


def code_cov(sim, outdir, ips, env):
    res = {}
    if sim == "verilator":
        for ip in ips:
            dats = glob.glob(os.path.join(outdir, "runs", ip, "*", "**", "coverage.dat"),
                             recursive=True)
            if not dats:
                continue
            cdir = os.path.join(outdir, "codecov", ip)
            os.makedirs(cdir, exist_ok=True)
            merged = os.path.join(cdir, "merged.dat")
            subprocess.run(["verilator_coverage", "--write", merged] + dats, env=env,
                           capture_output=True)
            p = subprocess.run(["verilator_coverage", "--annotate", os.path.join(cdir, "annotated"),
                                merged], env=env, capture_output=True, text=True)
            m = re.search(r"Total coverage \((\d+)/(\d+)\)\s+([\d.]+)%", p.stdout + p.stderr)
            res[ip] = {"summary": "line+toggle %s%% (%s/%s points)" % (m.group(3), m.group(1), m.group(2))
                       if m else "see " + cdir, "dir": cdir}
    elif sim == "vcs":
        for ip in ips:
            vdb = os.path.join(outdir, "build", ip, "simv.vdb")
            if not os.path.isdir(vdb):
                continue
            rdir = os.path.join(outdir, "codecov", ip)
            subprocess.run(["urg", "-dir", vdb, "-report", rdir, "-format", "both"], env=env,
                           capture_output=True)
            dash = os.path.join(rdir, "dashboard.txt")
            summ = "see " + rdir
            if os.path.exists(dash):
                txt = open(dash).read()
                m = re.search(r"SCORE\s+LINE.*?\n\s*([\d.\-]+.*)\n", txt)
                summ = ("SCORE LINE COND TOGGLE FSM BRANCH: " + m.group(1).strip()) if m else summ
            res[ip] = {"summary": summ, "dir": rdir}
    return res


# ------------------------------------------------------------------ report --
CSS = """
body{font:14px/1.5 system-ui,-apple-system,"Segoe UI","Noto Sans TC",sans-serif;margin:0;color:#1c2330;background:#f6f7f9}
header{background:#1f2a3a;color:#fff;padding:18px 28px}header h1{margin:0;font-size:20px}
header .meta{opacity:.75;font-size:12px;margin-top:4px}
main{padding:20px 28px;max-width:1300px}
h2{font-size:17px;margin:26px 0 8px;border-bottom:1px solid #d8dde5;padding-bottom:4px}
h3{font-size:15px;margin:18px 0 6px}
table{border-collapse:collapse;background:#fff;margin:6px 0 14px;font-size:13px}
th,td{border:1px solid #d8dde5;padding:4px 9px;text-align:left;vertical-align:top}
th{background:#eef1f5;font-weight:600}
.PASS{color:#137333;font-weight:600}.FAIL,.ERROR{color:#b3261e;font-weight:600}.SKIP{color:#8a6d00}
.bar{display:inline-block;height:9px;background:#dfe3ea;width:120px;border-radius:5px;vertical-align:middle;margin-right:6px}
.bar i{display:block;height:9px;border-radius:5px;background:#2f7d4f}
.low i{background:#c5862b}.bad i{background:#b3261e}
code{background:#eef1f5;padding:1px 4px;border-radius:3px;font-size:12px}
.miss{color:#8a1f1a;font-size:12px}
.kpi{display:inline-block;background:#fff;border:1px solid #d8dde5;border-radius:6px;padding:10px 16px;margin:0 10px 10px 0}
.kpi b{display:block;font-size:22px}
"""


def bar(p):
    cls = "" if p >= 90 else ("low" if p >= 60 else "bad")
    return '<span class="bar %s"><i style="width:%d%%"></i></span>%.1f%%' % (cls, int(p), p)


def write_report(sim, outdir, results, fcov, ccov, args):
    os.makedirs(os.path.join(outdir, "report"), exist_ok=True)
    e = html.escape
    n_pass = sum(1 for r in results if r["status"] == "PASS")
    rel = lambda p: os.path.relpath(p, os.path.join(outdir, "report"))
    o = ['<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">',
         "<title>pydv regression report (%s)</title><style>%s</style></head><body>" % (sim, CSS),
         "<header><h1>Magpie M1A · pydv regression (cocotb + pyuvm)</h1>",
         '<div class="meta">simulator %s · %s · cmd <code style="color:#fff;background:#33415a">%s</code></div></header><main>'
         % (e(sim), datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), e(" ".join(sys.argv[1:]) or "(defaults)"))]
    tot_cov = [v["total"] for v in fcov.values()]
    o.append('<div class="kpi">tests<b>%d / %d</b>passed</div>' % (n_pass, len(results)))
    if tot_cov:
        o.append('<div class="kpi">functional coverage (mean of IPs)<b>%.1f%%</b></div>' % (sum(tot_cov) / len(tot_cov)))
    o.append("<h2>Summary per IP</h2><table><tr><th>IP</th><th>tests</th><th>pass</th><th>fail</th>"
             "<th>functional coverage</th><th>code coverage</th></tr>")
    ips = sorted(set(r["ip"] for r in results) | set(fcov))
    for ip in ips:
        rs = [r for r in results if r["ip"] == ip]
        p = sum(1 for r in rs if r["status"] == "PASS")
        fc = bar(fcov[ip]["total"]) if ip in fcov else "–"
        cc = e(ccov[ip]["summary"]) if ip in ccov else ("n/a (icarus)" if sim == "icarus" else "–")
        o.append('<tr><td><a href="#%s">%s</a></td><td>%d</td><td class="PASS">%d</td><td class="%s">%d</td><td>%s</td><td>%s</td></tr>'
                 % (ip, ip, len(rs), p, "FAIL" if len(rs) - p else "", len(rs) - p, fc, cc))
    o.append("</table>")
    fails = [r for r in results if r["status"] != "PASS"]
    if fails:
        o.append("<h2>Failures</h2><table><tr><th>IP</th><th>test</th><th>seed</th><th>status</th><th>message</th><th>log</th></tr>")
        for r in fails:
            o.append('<tr><td>%s</td><td>%s</td><td>%d</td><td class="%s">%s</td><td>%s</td><td><a href="%s">sim.log</a></td></tr>'
                     % (r["ip"], r["test"], r["seed"], r["status"], r["status"], e(r.get("msg", "")), rel(r["log"])))
        o.append("</table>")
    for ip in ips:
        o.append('<h2 id="%s">%s</h2>' % (ip, ip))
        rs = sorted([r for r in results if r["ip"] == ip], key=lambda r: (r["test"], r["seed"]))
        if rs:
            o.append("<table><tr><th>test</th><th>seed</th><th>result</th><th>sim time</th><th>wall</th><th>log</th></tr>")
            for r in rs:
                simns = r.get("sim_ns")
                o.append('<tr><td>%s</td><td>%d</td><td class="%s">%s</td><td>%s</td><td>%ss</td><td><a href="%s">log</a></td></tr>'
                         % (r["test"], r["seed"], r["status"], r["status"],
                            ("%.1f us" % (float(simns) / 1000)) if simns else "", r.get("wall_s", ""), rel(r["log"])))
            o.append("</table>")
        if ip in fcov:
            o.append("<h3>Functional coverage (%d result files merged)</h3>" % fcov[ip]["files"])
            o.append("<table><tr><th>covergroup</th><th>item</th><th>bins hit</th><th>coverage</th><th>uncovered bins</th></tr>")
            m = fcov[ip]["merged"]
            for gn, g in fcov[ip]["score"].items():
                first = True
                for it, (h, t) in g["items"].items():
                    kind = "crosses" if it.startswith("x:") else "points"
                    nm = it[2:] if kind == "crosses" else it
                    bins = m[gn][kind][nm]["bins"]
                    al = m[gn][kind][nm].get("at_least", 1)
                    miss = [b for b, n in bins.items() if n < al]
                    ms = ", ".join(miss[:24]) + (" … (+%d)" % (len(miss) - 24) if len(miss) > 24 else "")
                    o.append("<tr><td>%s</td><td>%s</td><td>%d / %d</td><td>%s</td><td class=miss>%s</td></tr>"
                             % ("<b>%s</b> %s" % (e(gn), bar(g["pct"])) if first else "", e(it), h, t,
                                bar(100.0 * h / t if t else 100), e(ms)))
                    first = False
            o.append("</table>")
        if ip in ccov:
            o.append('<p>Code coverage: %s — <a href="%s">details</a></p>' % (e(ccov[ip]["summary"]), rel(ccov[ip]["dir"])))
    o.append("<h2>How to reproduce</h2><p>From the repo root: <code>dv/common/pydv/run.sh --sim %s --ip &lt;ip&gt; --test &lt;test&gt; --seeds 1 --seed0 &lt;seed&gt;</code>. "
             "Waves: add <code>--waves</code>. See <a href=\"%s\">pydv user guide</a>.</p>"
             % (e(sim), rel(os.path.join(HERE, "docs", "pydv_user_guide.html"))))
    o.append("</main></body></html>")
    p = os.path.join(outdir, "report", "index.html")
    with open(p, "w") as f:
        f.write("\n".join(o))
    return p


# -------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sim", default=os.environ.get("PYDV_SIM", "icarus"),
                    choices=["icarus", "verilator", "vcs"])
    ap.add_argument("--ip", default="", help="comma list (default all with a test module)")
    ap.add_argument("--test", default="", help="comma list of test names")
    ap.add_argument("--seeds", type=int, default=0, help="seeds per test (default: ips.yaml)")
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--cov", action="store_true", help="code coverage (verilator / vcs)")
    ap.add_argument("--waves", action="store_true")
    ap.add_argument("--pclken", default="one", choices=["one", "random"])
    ap.add_argument("--scale", type=int, default=1)
    ap.add_argument("--idle", type=int, default=0)
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL",
                    help="extra environment for every simulation (repeatable), e.g. PYDV_TCK_RATIO=3")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--keep-cov", action="store_true", help="do not wipe old coverage files")
    args = ap.parse_args()

    ips_all = load_ips()
    sel = [s for s in args.ip.split(",") if s] or list(ips_all)
    for s in sel:
        if s not in ips_all:
            raise SystemExit("unknown ip %s (ips.yaml)" % s)
    outdir = os.path.abspath(args.out) if args.out else os.path.join(HERE, "out", args.sim)
    os.makedirs(outdir, exist_ok=True)
    env = sim_env(args.sim)
    resf = os.path.join(outdir, "results.json")

    if args.report_only:
        results = json.load(open(resf)) if os.path.exists(resf) else []
        ips = sorted(set(r["ip"] for r in results))
    else:
        jobs_list = []
        ips = []
        for ip in sel:
            cfg = ips_all[ip]
            tests = discover_tests(ip, cfg)
            if args.test:
                tests = [t for t in tests if t in args.test.split(",")]
            if not tests:
                continue
            ips.append(ip)
            n = args.seeds or cfg.get("seeds", 1)
            for t in tests:
                for k in range(n):
                    jobs_list.append((ip, t, args.seed0 + k))
        if not args.keep_cov:
            for ip in ips:
                shutil.rmtree(os.path.join(outdir, "cov", ip), ignore_errors=True)
        opts = {"pclken": args.pclken, "scale": args.scale, "idle": args.idle,
                "env": dict(kv.split("=", 1) for kv in args.env)}
        results = []
        built = set()
        with cf.ProcessPoolExecutor(max_workers=max(1, args.jobs)) as ex:
            if not args.no_build:
                futs = {}
                for ip in ips:
                    while sum(1 for f in futs if not f.done()) >= args.jobs:
                        time.sleep(2)
                    wait_for_load()
                    futs[ex.submit(do_build, args.sim, ip, ips_all[ip], outdir, args.cov, args.waves)] = ip
                for f in cf.as_completed(futs):
                    ip, ok, log = f.result()
                    print("[build] %-11s %s  %s" % (ip, "ok" if ok else "FAILED", log), flush=True)
                    if ok:
                        built.add(ip)
                    else:
                        for (i, t, s) in jobs_list:
                            if i == ip:
                                results.append({"ip": i, "test": t, "seed": s, "status": "ERROR",
                                                "msg": "build failed", "log": log, "dir": ""})
            else:
                built = set(ips)
            pend = [j for j in jobs_list if j[0] in built]
            running = set()
            while pend or running:
                while pend and len(running) < args.jobs:
                    wait_for_load()             # flow/lib/throttle.py (MAGPIE_LOAD_FRAC)
                    ip, t, s = pend.pop(0)
                    running.add(ex.submit(do_test, args.sim, ip, ips_all[ip], outdir, t, s,
                                          args.cov, opts, args.waves))
                done, running = cf.wait(running, timeout=10, return_when=cf.FIRST_COMPLETED)
                running = set(running)
                for f in done:
                    r = f.result()
                    results.append(r)
                    print("[%s] %-11s %-22s seed=%-4d %5ss %s" % (r["status"], r["ip"], r["test"], r["seed"],
                                                                 r.get("wall_s", ""), r.get("msg", "")[:120]), flush=True)
        if args.keep_cov and os.path.exists(resf):
            old = [r for r in json.load(open(resf)) if (r["ip"], r["test"], r["seed"]) not in
                   {(x["ip"], x["test"], x["seed"]) for x in results}]
            results = old + results
        json.dump(results, open(resf, "w"), indent=1)
        ips = sorted(set(r["ip"] for r in results))

    fcov = merge_func_cov(outdir, ips)
    ccov = code_cov(args.sim, outdir, ips, env)
    rep = write_report(args.sim, outdir, results, fcov, ccov, args)
    npass = sum(1 for r in results if r["status"] == "PASS")
    print("\n%d/%d PASS" % (npass, len(results)))
    for ip in sorted(fcov):
        print("  %-11s functional coverage %.1f%%" % (ip, fcov[ip]["total"]))
    for ip in sorted(ccov):
        print("  %-11s code coverage %s" % (ip, ccov[ip]["summary"]))
    print("report:", rep)
    sys.exit(0 if npass == len(results) and results else 1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""TCL-FI cross-check of the VCS fault injection against SBY (yosys + smtbmc).

  run_xcheck.py <work> [--n 200] [--steps 80] [--jobs 3] [--seed S]

Both engines get the same closed problem and must agree exactly:
  * two copies of `core` (golden u_g, faulty u_f; RV32A=1, PMP 8), fed with the same recorded
    memory-input stream (kitchen_sink program, dv/cpu/fault/directed, first <steps> cycles);
  * one stuck-at-0/1 fault on one flop bit of u_f, active from cycle 0;
  * result = first cycle at which any core output differs (i_mem_addr, i_mem_en, d_mem_valid,
    d_mem_addr, d_mem_wdata, d_mem_wstrb, trap), or "none" within <steps> cycles.
VCS applies the fault the way run_fi_asil.py does (re-deposit after every clock edge); SBY applies
it structurally (connect -unset / -set on the flop output net after flatten) and finds the first
divergence with BMC. Faults are sampled from the v1.4 flop list (scalar and vector registers;
memory arrays are left out because yosys keeps them as memories).
Output: <work>/xcheck.tsv and a one-line verdict; exit 1 on any disagreement.
"""
import argparse, json, os, random, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
OSS = os.path.expanduser("~/tools/oss/oss-cad-suite/bin")
OUTS = "i_mem_addr i_mem_en d_mem_valid d_mem_addr d_mem_wdata d_mem_wstrb trap".split()

def sh(cmd, cwd=ROOT, env=None):
    return subprocess.run(cmd, shell=True, cwd=cwd, executable="/bin/bash", capture_output=True, text=True, env=env)

def rtl_files():
    return sh(f"MAGPIE_ROOT={ROOT} bash dv/cpu/regress/legacy/rtl_files.sh").stdout.split()

def harness(vec, steps):
    rom = "\n".join(f"            {i}: v = {{1'b{r}, 32'h{a}, 32'h{b}}};" for i, (r, a, b) in enumerate(vec[:steps]))
    ports = lambda p: ", ".join(f".{o}({p}_{o})" for o in OUTS)
    decl = "\n".join(f"    wire [31:0] g_{o}, f_{o};" for o in OUTS)
    return f"""`timescale 1ns/1ns
module xcheck(input clk);
    reg [8:0] cyc = 0;
    always @(posedge clk) if (cyc != 9'h1ff) cyc <= cyc + 1;
    function [64:0] vecf(input [8:0] c); reg [64:0] v; begin
        case (c)
{rom}
            default: v = {{1'b1, 32'h00000013, 32'h0}};
        endcase
        vecf = v; end endfunction
    wire [64:0] vv = vecf(cyc);
    wire resetn = vv[64]; wire [31:0] irdata = vv[63:32], drdata = vv[31:0];
{decl}
`define XC_CORE(name, p) core #(.RV32A(1), .PMP_ENTRIES(8)) name ( \\
        .clk(clk), .resetn(resetn), .reset_pc(32'h0), .trap(p``_trap), .core_wfi(), .mem_stall(1'b0), \\
        .i_mem_addr(p``_i_mem_addr), .i_mem_en(p``_i_mem_en), .i_mem_rdata(irdata), \\
        .d_mem_valid(p``_d_mem_valid), .d_mem_addr(p``_d_mem_addr), .d_mem_wdata(p``_d_mem_wdata), \\
        .d_mem_wstrb(p``_d_mem_wstrb), .d_mem_rdata(drdata), .irq_external_pulse(1'b0), .mtip(1'b0), \\
        .msip(1'b0), .meip(1'b0), .dm_halt_req(1'b0), .dm_resume_req(1'b0), .dm_hart_halted(), .debug_mode_o(), \\
        .dm_acc_en(1'b0), .dm_acc_write(1'b0), .dm_acc_regno(16'h0), .dm_acc_wdata(32'h0), .dm_acc_rdata(), \\
        .dm_acc_err(), .dbg_pc(), .dbg_instr(), .dbg_state(), .bp_pred_taken_o(), .bp_pred_target_o(), \\
        .bp_ext_taken_i(1'b0), .bp_ext_target_i(32'h0))
    `XC_CORE(u_g, g);
    `XC_CORE(u_f, f);
    // compared only once reset has been released for a cycle (pre-reset values are meaningless)
    reg rq = 1'b0; always @(posedge clk) rq <= resetn;
    wire diff = rq && resetn && ({{{", ".join("g_" + o for o in OUTS)}}} != {{{", ".join("f_" + o for o in OUTS)}}});
`ifdef FORMAL
    always @(posedge clk) if (cyc < {steps}) assert (!diff);
`endif
endmodule
"""

def score(j):
    """first divergence cycle from an SBY job dir: -1 = none within depth, None = no verdict.
    Assertions inside always @(posedge clk) are checked one step after the sampled state, so
    step/frame N corresponds to VCS cycle N-1. abc bmc3 sometimes fails to replay its witness
    (aigsmt), then the frame from the ABC log is used."""
    lf = f"{j}/x/logfile.txt"; el = f"{j}/x/engine_0/logfile.txt"
    t = open(lf).read() if os.path.exists(lf) else ""
    if "DONE (PASS" in t: return -1
    m = re.search(r"failed assertion .* step (\d+)", t)
    if m: return int(m.group(1)) - 1
    e = open(el).read() if os.path.exists(el) else ""
    m = re.search(r"was asserted in frame (\d+)", e)
    if m: return int(m.group(1)) - 1
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work"); ap.add_argument("--n", type=int, default=200); ap.add_argument("--steps", type=int, default=80)
    ap.add_argument("--rescore", action="store_true", help="re-read existing SBY logs and xcheck.tsv")
    ap.add_argument("--jobs", type=int, default=3); ap.add_argument("--seed", type=int, default=20261128)
    a = ap.parse_args()
    W = os.path.abspath(a.work); os.makedirs(W, exist_ok=True); rnd = random.Random(a.seed)
    if a.rescore:
        import csv
        rows = list(csv.DictReader(open(f"{W}/xcheck.tsv"), delimiter="	")); agree = na = 0
        for x in rows:
            y = score(f"{W}/sby/f{int(x['id']):03d}")
            if y is None and x["net"].startswith("u_bp."): x["agree"] = "na"; na += 1
            else: x["agree"] = str(int(x["vcs_first"] == str(y))); agree += x["agree"] == "1"
            x["sby_first"] = y
        with open(f"{W}/xcheck_rescored.tsv", "w") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="	"); w.writeheader(); w.writerows(rows)
        div = sum(1 for x in rows if x["vcs_first"] not in ("-1", "None"))
        print(f"xcheck: {len(rows)} faults, {na} not applicable (memory array), {div} diverge in VCS; agree {agree}/{len(rows) - na}")
        sys.exit(0 if agree == len(rows) - na else 1)
    env = "source flow/lib/env.sh >/dev/null 2>&1;"
    # 1. record the input stream of kitchen_sink on the real bench
    k = f"{W}/rec"; os.makedirs(k, exist_ok=True)
    r = sh(f"{env} riscv64-unknown-elf-gcc -march=rv32ima_zicsr_zifencei -mabi=ilp32 -nostartfiles -nostdlib "
           f"-Wl,-Bstatic,-T,dv/cpu/regress/legacy/rv32a_directed/firmware.lds -o {k}/fw.elf dv/cpu/fault/directed/kitchen_sink.S && "
           f"riscv64-unknown-elf-objcopy -O verilog --verilog-data-width=4 {k}/fw.elf {k}/firmware.hex && "
           f"vcs -full64 -sverilog -timescale=1ns/1ns +incdir+rtl -top tb_spec_directed {' '.join(rtl_files())} "
           f"dv/cpu/fault/directed/tb_spec_directed.v dv/cpu/fault/xcheck/record_bind.sv -Mdir={k}/csrc -o {k}/simv > {k}/build.log 2>&1 && "
           f"cd {k} && ./simv +vcs+lic+wait -no_save > sim.log 2>&1")
    vec = [l.split() for l in open(f"{k}/xcheck_vec.txt")]
    vec = [(x[0], x[1].replace("x", "0"), x[2].replace("x", "0")) for x in vec]
    open(f"{W}/xcheck.v", "w").write(harness(vec, a.steps))
    # 2. faults: scalar / vector flops of the core (not memory arrays)
    fl = json.load(open(os.path.join(ROOT, "dv/cpu/fault/data/cpu_m1_top_flops.json")))
    # memory arrays (also 1-bit ones such as u_bp.valid0[i]) stay yosys memories: not injectable here
    pop = [(r["path"][len("u_core."):], b[-1] if r["dims"] else 0, r["dims"]) for r in fl["regs"]
           if r["path"].startswith("u_core.") and r["dims"] <= 1 and not r["path"].startswith("u_core.u_bp.")
           and not r["path"].endswith(("u_rfu.regs",)) for b in r["bits"]]
    faults = [(*rnd.choice(pop), rnd.randrange(2)) for _ in range(a.n)]
    # 3. VCS: one simv, fault chosen by plusargs through a generated task
    regs = sorted({(p, d) for p, _, d, _ in faults})
    arms = "\n".join(f"            {i}: begin if (v) xcheck.u_f.{p}{'[b]' if d else ''} = 1'b1; else xcheck.u_f.{p}{'[b]' if d else ''} = 1'b0; end"
                     for i, (p, d) in enumerate(regs))
    open(f"{W}/tb_xcheck.sv", "w").write(f"""`timescale 1ns/1ns
module tb_xcheck;
    reg clk = 0; always #5 clk = ~clk;
    xcheck xcheck(.clk(clk));
    integer sel = -1, b = 0, v = 0, first = -1;
    task automatic stuck; case (sel)
{arms}
            default: ; endcase endtask
    initial begin void'($value$plusargs("sel=%d", sel)); void'($value$plusargs("b=%d", b)); void'($value$plusargs("v=%d", v)); end
    always @(posedge clk) begin #1; stuck; end
    initial begin #1; stuck; end
    always @(negedge clk) if (first < 0 && xcheck.cyc < {a.steps} && xcheck.diff === 1'b1) first = xcheck.cyc;
    always @(negedge clk) if (xcheck.cyc == {a.steps}) begin $display("XCHECK first=%0d", first); $finish; end
endmodule
""")
    r = sh(f"{env} vcs -full64 -sverilog -timescale=1ns/1ns +incdir+rtl +vcs+initreg+random {' '.join(rtl_files())} {W}/xcheck.v {W}/tb_xcheck.sv "
           f"-top tb_xcheck -Mdir={W}/csrc -o {W}/simv > {W}/build.log 2>&1")
    if r.returncode: sys.exit(f"vcs failed: {W}/build.log")
    def vcs_one(i):
        p, b, d, v = faults[i]
        o = sh(f"{W}/simv +vcs+lic+wait -no_save +vcs+initreg+0 +sel={regs.index((p, d))} +b={b} +v={v}", cwd=W).stdout
        m = re.search(r"XCHECK first=(-?\d+)", o)
        return int(m.group(1)) if m else None
    # 4. SBY: one job per fault, structural stuck-at after flatten
    # yosys-slang front end on a scratch RTL copy with automatic functions (as lane/formal run_fpv.sh)
    srt = f"{W}/rtl_slang"; shutil.rmtree(srt, ignore_errors=True); shutil.copytree(os.path.join(ROOT, "rtl"), srt)
    sh("perl -pi -e 's/\\bfunction\\s+(?!automatic)/function automatic /' " + srt + "/*.v")
    files = " ".join(os.path.join(srt, os.path.basename(f)) for f in rtl_files() if not f.endswith(("pmp.v", "def.vh")))
    def sby_one(i):
        p, b, d, v = faults[i]
        j = f"{W}/sby/f{i:03d}"; os.makedirs(j, exist_ok=True)
        net = f"u_f.{p}" + (f"[{b}]" if d else "")   # yosys SigSpec: name[bit], no space
        open(f"{j}/x.sby", "w").write(f"""[options]
mode bmc
depth {a.steps + 1}
[engines]
abc bmc3
[script]
plugin -i slang
read_slang -D FORMAL -I {srt} --top xcheck {files} {W}/xcheck.v
hierarchy -top xcheck
proc
flatten
setundef -zero -init
connect -unset {net}
connect -set {net} 1'b{v}
memory_map
prep -top xcheck
[files]
""")
        sh(f"PATH={OSS}:$PATH timeout 3600 sby -f x.sby > sby.log 2>&1", cwd=j)
        return score(j)
    t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as ex:
        vres = list(ex.map(vcs_one, range(a.n)))
        sres = list(ex.map(sby_one, range(a.n)))
    agree = 0
    with open(f"{W}/xcheck.tsv", "w") as f:
        f.write("id\tnet\tbit\tvalue\tvcs_first\tsby_first\tagree\n")
        for i, ((p, b, d, v), x, y) in enumerate(zip(faults, vres, sres)):
            ok = x is not None and x == y; agree += ok
            f.write(f"{i}\t{p}\t{b}\t{v}\t{x}\t{y}\t{int(ok)}\n")
    div = sum(1 for x in vres if x is not None and x >= 0)
    print(f"xcheck: {a.n} stuck-at faults, {div} diverge within {a.steps} cycles in VCS; VCS/SBY agree on {agree}/{a.n} "
          f"({time.time() - t0:.0f} s)")
    sys.exit(0 if agree == a.n else 1)

if __name__ == "__main__":
    main()

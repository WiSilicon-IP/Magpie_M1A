#!/usr/bin/env python3.12
"""m1a3 self-modifying-code / stale-prediction fetch cases, compared with Spike commit by commit.

Each program first trains the BTB with a jump at `sp` (a 32-bit JAL that spans a word boundary, or a 16-bit
C.J in the high half), then patches that location with a different instruction (sh + FENCE.I) and executes it
again. The stale BTB entry (other length / target / not a branch any more) must never change what executes.
Regression for the fetch drop_tail race (a stale span tail word became the first word of the jump target;
ERRATA-0031 in M1A v1.x, fixed in rtl/fetch.v). Timing matters, so every case runs over a range of data
latencies and grant denial.

Reuses the RV32A directed flow (dv/cpu/amo/amo_lockstep.py: tb_m1a3_riscvdv, Spike rv32imac).
  smc_lockstep.py <work> [--m1a3 <tree>]
"""
import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]   # repo root (works in any worktree)


def cj(offset: int) -> int:
    """C.J encoding for a byte offset."""
    o = offset & 0xfff
    b = lambda i: (o >> i) & 1
    imm = (b(11) << 12) | (b(4) << 11) | (b(9) << 10) | (b(8) << 9) | (b(10) << 8) | (b(6) << 7) | \
          (b(7) << 6) | (b(3) << 5) | (b(2) << 4) | (b(1) << 3) | (b(5) << 2)
    return 0xa001 | imm


def jal(offset: int) -> int:
    """JAL x0 encoding for a byte offset."""
    o = offset & 0x1fffff
    b = lambda hi, lo: (o >> lo) & ((1 << (hi - lo + 1)) - 1)
    return (b(20, 20) << 31) | (b(10, 1) << 21) | (b(11, 11) << 20) | (b(19, 12) << 12) | 0x6f


def layout(train: list[str]) -> list[str]:
    # sp = 64-byte aligned + 2 (a 32-bit instruction there spans two words); t1 = sp + 16, t2 = sp + 20
    # .option norelax: linker relaxation would shrink code before the alignment directives
    return [".option norelax", "la x10, sp", "la x11, after", "jalr x0, 0(x10)",
            ".balign 64", ".2byte 1", "sp:"] + train + [
            ".balign 64", "t1: jalr x0, 0(x11)", "t2: jalr x0, 0(x11)", "after: la x20, 9f"]


def patch16(value: int) -> list[str]:
    return [f"li x5, {value:#x}", "sh x5, 0(x10)", "fence.i", "la x11, 9f", "jalr x0, 0(x10)", "9:"]


def patch32(value: int) -> list[str]:
    return [f"li x5, {value & 0xffff:#x}", "sh x5, 0(x10)", f"li x5, {value >> 16:#x}", "sh x5, 2(x10)",
            "fence.i", "la x11, 9f", "jalr x0, 0(x10)", "9:"]


def cases() -> dict:
    T1, T2 = 62, 66          # t1 / t2 offsets from sp (sp = base + 2, t1 = base + 64)
    span_jal = [f".4byte {jal(T1):#x}"]        # 32-bit JAL at sp, spans words
    c = {
        # the original failure: same target, now 16-bit
        "span_to_cj_same": (layout(span_jal) + patch16(cj(T1)), 0),
        # other target, now 16-bit: mispredicted target and length
        "span_to_cj_other": (layout(span_jal) + patch16(cj(T2)), 0),
        # not a branch any more: c.nop, then the old high half (c.addi4spn) and the nop padding to t1
        "span_to_cnop": (layout(span_jal) + patch16(0x0001), 0),
        # reverse: trained 16-bit C.J in the high half, patched to a spanning 32-bit JAL
        "cj_to_span": (layout([f".2byte {cj(T1):#x}", ".2byte 0"]) + patch32(jal(T2)), 0),
    }
    # run the patched jump several times (the BTB entry is retrained each time)
    loop = layout(span_jal) + [f"li x5, {cj(T1):#x}", "sh x5, 0(x10)", "fence.i", "li x12, 4",
                               "la x11, 8f", "8: addi x12, x12, -1", "beqz x12, 9f", "jalr x0, 0(x10)", "9:"]
    c["span_to_cj_loop"] = (loop, 0)
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('work', type=Path)
    ap.add_argument('--m1a3', type=Path, default=ROOT)
    a = ap.parse_args()
    tree = a.m1a3.resolve()
    rc = 0
    for dlat, deny in ((0, 0), (1, 0), (2, 30), (3, 0), (4, 50), (6, 0), (8, 0), (8, 30)):
        work = a.work.resolve() / f'd{dlat}_g{deny}'
        driver = (f"import importlib.util, sys\n"
                  f"spec = importlib.util.spec_from_file_location('amo', '{tree}/dv/cpu/amo/amo_lockstep.py')\n"
                  f"amo = importlib.util.module_from_spec(spec); spec.loader.exec_module(amo)\n"
                  f"sys.path.insert(0, '{Path(__file__).parent}')\n"
                  f"import smc_lockstep as s\n"
                  f"c = s.cases(); amo.CASES = list(c); amo.prog = c.__getitem__\n"
                  f"sys.argv = ['amo', '{work}', '--m1a3', '{tree}', '--jobs', '3', '--dlat', '{dlat}', '--deny', '{deny}']\n"
                  f"raise SystemExit(amo.main())\n")
        r = subprocess.run([sys.executable, '-c', driver], capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or ['no output'])[-1]
        print(f'dlat={dlat} deny={deny}: {last}')
        if r.returncode:
            rc = 1
            print('\n'.join(l for l in r.stdout.splitlines() if l.startswith('FAIL')))
    return rc


if __name__ == '__main__':
    raise SystemExit(main())

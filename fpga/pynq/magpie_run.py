#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""magpie_run.py -- run Magpie M1A firmware examples on a PYNQ-Z2 (PYNQ Linux).

Each example is a PYNQ overlay bit/<example>.bit + bit/<example>.hwh: the same
FPGA design with that example's firmware in the SoC boot ROM. For every
example this script loads the overlay, releases the SoC from reset, prints the
SoC console (its UART, captured in the FPGA) and waits for "[<example>] PASS"
or "FAIL". A summary table ends the run.

  sudo -E python3 magpie_run.py                 # every example in bit/
  sudo -E python3 magpie_run.py uart_hello      # one or more by name
  sudo -E python3 magpie_run.py -l              # list examples
  sudo -E python3 magpie_run.py -i uart_hello   # interactive console (Ctrl-C to quit)
On PYNQ v3 images run `source /etc/profile.d/pynq_venv.sh` first (or use the
pynq-venv python), since the pynq package lives in that environment.
"""
import argparse
import glob
import os
import sys
import time

CTRL_BASE = 0x4000_0000          # magpie_pynq_ctrl on M_AXI_GP0
REG_ID, REG_CTRL, REG_STATUS, REG_RXDATA, REG_RXCOUNT, REG_TXDATA, REG_CLK, REG_CYCLES = range(0, 0x20, 4)
CTRL_RUN, CTRL_SELFTEST, CTRL_RXCLR = 1, 2, 4
MAGIC = 0x4D47_5059

HERE = os.path.dirname(os.path.abspath(__file__))
BITDIR = os.path.join(HERE, "bit")


def examples():
    return sorted(os.path.splitext(os.path.basename(b))[0] for b in glob.glob(os.path.join(BITDIR, "*.bit")))


class Magpie:
    def __init__(self, name):
        from pynq import MMIO, Overlay
        self.name = name
        self.ov = Overlay(os.path.join(BITDIR, name + ".bit"))
        self.mmio = MMIO(CTRL_BASE, 0x1000)
        ident = self.mmio.read(REG_ID)
        if ident != MAGIC:
            raise RuntimeError(f"control block ID 0x{ident:08x}, expected 0x{MAGIC:08x}")
        self.clk_hz = self.mmio.read(REG_CLK)

    def start(self):
        self.mmio.write(REG_CTRL, CTRL_SELFTEST | CTRL_RXCLR)      # hold, clear console
        time.sleep(0.01)
        self.mmio.write(REG_CTRL, CTRL_SELFTEST | CTRL_RUN)        # release

    def read_console(self):
        out = bytearray()
        while True:
            v = self.mmio.read(REG_RXDATA)
            if not v & 0x100:
                return bytes(out)
            out.append(v & 0xFF)

    def status(self):
        s = self.mmio.read(REG_STATUS)
        return {"pass": s & 1, "fail": (s >> 1) & 1, "trap": (s >> 2) & 1,
                "rst_cause": (s >> 3) & 7, "overflow": (s >> 8) & 1}

    def send(self, data):
        for b in data:
            while self.mmio.read(REG_STATUS) & 0x200:
                pass
            self.mmio.write(REG_TXDATA, b)


def run_one(name, timeout, quiet=False):
    m = Magpie(name)
    m.start()
    t0, text, result = time.time(), "", "TIMEOUT"
    while time.time() - t0 < timeout:
        chunk = m.read_console().decode("ascii", "replace")
        if chunk:
            text += chunk
            if not quiet:
                sys.stdout.write(chunk)
                sys.stdout.flush()
        st = m.status()
        if f"[{name}] PASS" in text and st["pass"]:
            result = "PASS"
        elif f"[{name}] FAIL" in text or st["fail"]:
            result = "FAIL"
        if result != "TIMEOUT":
            time.sleep(0.05)
            tail = m.read_console().decode("ascii", "replace")
            text += tail
            if tail and not quiet:
                sys.stdout.write(tail)
            break
        time.sleep(0.005)
    st = m.status()
    cycles = m.mmio.read(REG_CYCLES)
    if st["overflow"]:
        result += " (console overflow)"
    detail = ""
    for line in text.splitlines():
        if f"[{name}] FAIL" in line:
            detail = line.strip()
    return result, cycles, m.clk_hz, detail


def interactive(name):
    m = Magpie(name)
    m.start()
    import select
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    print(f"--- {name}: SoC console, Ctrl-C to quit ---")
    try:
        tty.setcbreak(fd)
        while True:
            sys.stdout.write(m.read_console().decode("ascii", "replace"))
            sys.stdout.flush()
            if select.select([sys.stdin], [], [], 0.01)[0]:
                m.send(os.read(fd, 64))
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("example", nargs="*", help="example names (default: all in bit/)")
    ap.add_argument("-l", "--list", action="store_true", help="list examples")
    ap.add_argument("-i", "--interactive", metavar="EX", help="interactive console for one example")
    ap.add_argument("-t", "--timeout", type=float, default=10.0, help="seconds per example (default 10)")
    ap.add_argument("-q", "--quiet", action="store_true", help="only print the summary")
    a = ap.parse_args()
    if a.list:
        print("\n".join(examples()))
        return 0
    if a.interactive:
        interactive(a.interactive)
        return 0
    names = a.example or examples()
    if not names:
        print(f"no bitstreams in {BITDIR}")
        return 2
    rows = []
    for n in names:
        print(f"\n===== {n} =====")
        try:
            res, cyc, hz, detail = run_one(n, a.timeout, a.quiet)
        except Exception as e:                      # keep going with the next example
            res, cyc, hz, detail = "ERROR", 0, 0, str(e)
        rows.append((n, res, cyc, hz, detail))
    print("\n===== Magpie M1A on PYNQ-Z2: summary =====")
    for n, res, cyc, hz, detail in rows:
        ms = f"{cyc / hz * 1e3:8.2f} ms" if hz else "        -"
        print(f"{n:16s} {res:10s} {ms}  {detail}")
    npass = sum(r[1] == "PASS" for r in rows)
    print(f"{npass}/{len(rows)} PASS")
    return 0 if npass == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())

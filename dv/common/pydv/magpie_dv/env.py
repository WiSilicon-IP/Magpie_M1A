# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Base environment and base test shared by every IP testbench.

    class MyTest(MagpieTest):
        SPEC = "ip/periph/apb_gpio/regs/apb_gpio.yaml"
        def build_model(self):        # optional: IP reference model, agents, cov
            ...
        async def body(self):         # stimulus
            await self.ral.write("OE", 0xFF)

    @pyuvm.test()
    class gpio_smoke(MyTest): ...

Environment variables (set by dv/common/pydv/run.py, all optional):
    PYDV_COV_DIR     directory for <test>.<seed>.cov.json exports
    PYDV_PCLKEN      one | random      (APB PCLKEN stimulus)
    PYDV_SCALE       integer multiplier for random-test iteration counts
    PYDV_IDLE        max random idle cycles between APB transfers
"""
import os
import random

import cocotb
from cocotb.triggers import FallingEdge, Timer
from pyuvm import ConfigDB, uvm_env, uvm_subscriber, uvm_test

from .apb import ApbAgent, ApbBus, ApbXferSeq
from .clkrst import reset_dut, start_clock
from .cov import Covergroup, CoverageDB
from .ral import RegModel
from .scoreboard import Scoreboard


def ip_config():
    return {
        "cov_dir": os.environ.get("PYDV_COV_DIR", ""),
        "pclken": os.environ.get("PYDV_PCLKEN", "one"),
        "scale": int(os.environ.get("PYDV_SCALE", "1") or 1),
        "idle": int(os.environ.get("PYDV_IDLE", "0") or 0),
        "seed": int(getattr(cocotb, "RANDOM_SEED", 1) or 1),
    }


class RalAdapter:
    """RegModel front door -> one-item sequence on the APB sequencer."""

    def __init__(self, seqr):
        self.seqr = seqr

    async def transfer(self, item):
        seq = ApbXferSeq("ral", item.addr, item.write, item.data, item.strb, item.prot)
        await seq.start(self.seqr)
        return seq.item


class RalPredictor(uvm_subscriber):
    """Monitor -> RegModel.predict (+ register access coverage)."""

    def end_of_elaboration_phase(self):
        self.ral = ConfigDB().get(self, "", "ral")
        self.cg = None
        if self.ral is not None:
            r = self.ral
            self.cg = Covergroup("%s.regs" % r.name, "register access (auto from spec)")
            bins = {}
            for g in r.regs:
                if any(f.readable for f in g.fields):
                    bins["%s.rd" % g.name] = ("%s.rd" % g.name)
                if g.write_mask():
                    bins["%s.wr" % g.name] = ("%s.wr" % g.name)
            if r.pslverr_unmapped:
                bins["unmapped.slverr"] = "unmapped.slverr"
            self.cg.point("access", bins)

    def write(self, it):
        if self.ral is None:
            return
        self.ral.predict(it)
        off = (it.addr - self.ral.base) & ((1 << self.ral.addr_bits) - 1)
        g = self.ral.by_off.get(off & ~3)
        key = ("%s.%s" % (g.name, "wr" if it.write else "rd")) if g else \
              ("unmapped.slverr" if it.slverr else None)
        if key and self.cg:
            self.cg.sample(access=key)


class MagpieEnv(uvm_env):
    def build_phase(self):
        self.apb = ApbAgent("apb", self)
        self.pred = RalPredictor("pred", self)

    def connect_phase(self):
        self.apb.mon.ap.connect(self.pred.analysis_export)


class MagpieTest(uvm_test):
    SPEC = None             # regtool spec path (repo-relative)
    BASE = 0
    CLK = "pclk"
    RST = "presetn"
    PERIOD_NS = 10
    TIMEOUT_NS = 20_000_000
    APB = True              # False: DUT has no APB completer port (no agent / RAL)
    RST_ACTIVE_LOW = True

    # ------------------------------------------------------------------ build
    def build_phase(self):
        self.dut = cocotb.top
        self.cfg = ip_config()
        self.rng = random.Random(self.cfg["seed"])
        self.clk = getattr(self.dut, self.CLK)
        self.rstn = getattr(self.dut, self.RST)
        CoverageDB.clear()
        self.sb = Scoreboard("sb", self.logger)
        self.ral = RegModel.from_spec(self.SPEC, self.BASE) if (self.SPEC and self.APB) else None
        self.bus = None
        self.env = None
        if self.APB:
            self.bus = ApbBus(self.dut, self.clk, pclken_mode=self.cfg["pclken"],
                              seed=self.cfg["seed"])
            self.bus.idle_max = self.cfg["idle"]
            ConfigDB().set(None, "*", "apb_bus", self.bus)
            ConfigDB().set(None, "*", "ral", self.ral)
            self.env = MagpieEnv("env", self)
        self.build_model()

    def build_model(self):
        """Hook: create IP reference model, protocol agents, covergroups."""

    def connect_phase(self):
        if self.ral is not None and self.env is not None:
            self.ral.bind(RalAdapter(self.env.apb.seqr))
            self.ral.log = self.logger
        self.connect_model()

    def connect_model(self):
        """Hook."""

    # -------------------------------------------------------------------- run
    async def run_phase(self):
        self.raise_objection()
        start_clock(self.clk, self.PERIOD_NS)
        self.drive_defaults()
        await reset_dut(self.clk, self.rstn, active_low=self.RST_ACTIVE_LOW)
        if self.ral is not None:
            self.ral.reset()
        await self.post_reset()
        body = cocotb.start_soon(self.body())
        tmo = Timer(self.TIMEOUT_NS, unit="ns")
        res = await cocotb.triggers.First(body, tmo)
        if res is tmo:
            body.cancel()
            self.sb._err("test body timed out after %d ns" % self.TIMEOUT_NS)
        await self.drain()
        self.finish()
        self.drop_objection()

    def drive_defaults(self):
        """Hook: give DUT inputs (pins) a defined value before reset release."""

    async def post_reset(self):
        """Hook."""

    async def body(self):
        raise NotImplementedError

    async def drain(self):
        """Hook: wait for in-flight protocol traffic before final checks."""
        for _ in range(10):
            await FallingEdge(self.clk)

    async def cycles(self, n):
        for _ in range(n):
            await FallingEdge(self.clk)

    # ------------------------------------------------------------ end of test
    def finish(self):
        self.sb.final_check()
        errs = list(self.sb.errors)
        if self.ral is not None:
            errs += self.ral.errors
        errs += CoverageDB.inst().errors()
        errs += self.extra_errors()
        self.export_cov(not errs)
        if errs:
            for e in errs[:30]:
                self.logger.error(e)
            raise AssertionError("%d check(s) failed, first: %s" % (len(errs), errs[0]))
        self.logger.info("PASS ral_checks=%d sb=%s" % (
            self.ral.checks if self.ral else 0, self.sb.summary()["matches"]))

    def extra_errors(self):
        return []

    def export_cov(self, passed):
        d = self.cfg["cov_dir"]
        if not d:
            return
        name = type(self).__name__
        CoverageDB.inst().export(os.path.join(d, "%s.%d.cov.json" % (name, self.cfg["seed"])),
                                 {"test": name, "seed": self.cfg["seed"], "pass": passed,
                                  "ip": self.ral.name if self.ral else ""})

    # ------------------------------------------------- generic register tests
    async def reg_reset_check(self):
        """Read every register; predictor compares non-volatile bits to reset."""
        for r in self.ral.regs:
            await self.ral.read(r.name)

    async def reg_bitbash(self, exclude=(), patterns=(0xFFFFFFFF, 0x0, 0xA5A5A5A5, 0x5A5A5A5A)):
        """Write patterns into RW/WO fields of registers without side effects
        (not swmod, not in `exclude`), read back, then restore reset value."""
        for r in self.ral.regs:
            if r.name in exclude or r.swmod:
                continue
            rw = sum(f.mask for f in r.fields if f.access == "RW")
            if not rw:
                continue
            for p in list(patterns) + [self.rng.getrandbits(32)]:
                await self.ral.write(r.name, p & rw | (r.reset_val & ~rw))
                await self.ral.read(r.name)
            await self.ral.write(r.name, r.reset_val)

    async def reg_strobe_check(self, exclude=()):
        """Byte-lane writes: only strobed lanes of RW fields may change."""
        for r in self.ral.regs:
            if r.name in exclude or r.swmod:
                continue
            rw = sum(f.mask for f in r.fields if f.access == "RW")
            if not rw:
                continue
            for strb in (0x1, 0x2, 0x4, 0x8, 0x5, 0xA):
                await self.ral.write(r.name, self.rng.getrandbits(32) & rw, strb)
                await self.ral.read(r.name)
            await self.ral.write(r.name, r.reset_val)

    async def unmapped_check(self, n=8):
        for off in self.ral.unmapped_offsets(n, self.rng):
            await self.ral.raw(off, write=bool(self.rng.getrandbits(1)),
                               data=self.rng.getrandbits(32))

# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""APB4 agent (requester side) for the Magpie APB peripherals.

    ApbBus      signal bundle + cycle-accurate transfer engine (no UVM)
    ApbItem     sequence item (addr, write, data, strb, prot -> rdata, slverr)
    ApbDriver   pyuvm driver: pulls items, calls ApbBus.transfer()
    ApbMonitor  pyuvm monitor: publishes every completed transfer on .ap
    ApbAgent    sequencer + driver + monitor (active) or monitor only
    ApbXferSeq  one-transfer sequence used by the register model front door

Protocol notes
  * Drive and sample on the falling edge (see clkrst.py).
  * PCLKEN (ARM APB clock enable) is honoured: a phase only advances on a
    rising edge where pclken=1.  With cfg pclken="random" a background
    coroutine toggles pclken so DUT qualification of PSEL&PENABLE&PREADY&PCLKEN
    is exercised.
  * Optional ports (pprot, pstrb, pclken, pslverr, pready) may be absent.
"""
import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge
from pyuvm import (ConfigDB, uvm_agent, uvm_analysis_port, uvm_driver,
                   uvm_monitor, uvm_sequence, uvm_sequence_item,
                   uvm_sequencer)


def _sig(dut, name):
    try:
        return getattr(dut, name)
    except AttributeError:
        return None


def _int(sig, default=0):
    if sig is None:
        return default
    v = sig.value
    try:
        return int(v)
    except ValueError:          # X/Z -> treat as error marker
        return None


class ApbItem(uvm_sequence_item):
    def __init__(self, name="apb_item", addr=0, write=False, data=0, strb=0xF, prot=0):
        super().__init__(name)
        self.addr = addr
        self.write = write
        self.data = data          # pwdata for writes
        self.strb = strb
        self.prot = prot
        self.rdata = None         # filled by driver / monitor
        self.slverr = None
        self.t_ns = None          # completion time

    def __str__(self):
        kind = "WR" if self.write else "RD"
        d = self.data if self.write else self.rdata
        ds = "x" if d is None else "%08x" % d
        return "%s @%03x %s strb=%x%s" % (kind, self.addr, ds, self.strb,
                                          " SLVERR" if self.slverr else "")

    def do_copy(self, rhs):
        super().do_copy(rhs)
        for k in ("addr", "write", "data", "strb", "prot", "rdata", "slverr", "t_ns"):
            setattr(self, k, getattr(rhs, k))


class ApbBus:
    """Signal bundle for one APB4 completer.  `prefix` lets one TB top hold
    several buses (e.g. 'apb0_')."""

    def __init__(self, dut, clk, prefix="", pclken_mode="one", seed=None, psel_index=None):
        s = lambda n: _sig(dut, prefix + n)
        self.clk = clk
        self.psel = s("psel")
        self.penable = s("penable")
        self.pwrite = s("pwrite")
        self.paddr = s("paddr")
        self.pwdata = s("pwdata")
        self.pstrb = s("pstrb")
        self.pprot = s("pprot")
        self.prdata = s("prdata")
        self.pready = s("pready")
        self.pslverr = s("pslverr")
        self.pclken = s("pclken")
        self.psel_index = psel_index      # for one-hot psel vectors (bridge side)
        self.pclken_mode = pclken_mode
        self.rng = random.Random(seed)
        self.idle_max = 0                 # random idle cycles between transfers
        self._init()

    def _init(self):
        self.psel.value = 0
        self.penable.value = 0
        self.pwrite.value = 0
        self.paddr.value = 0
        self.pwdata.value = 0
        if self.pstrb is not None:
            self.pstrb.value = 0
        if self.pprot is not None:
            self.pprot.value = 0
        if self.pclken is not None:
            self.pclken.value = 1
            if self.pclken_mode == "random":
                cocotb.start_soon(self._pclken_gen())

    async def _pclken_gen(self):
        while True:
            await RisingEdge(self.clk)
            self.pclken.value = 1 if self.rng.random() < 0.6 else 0

    def _en(self):
        return _int(self.pclken, 1) == 1

    async def transfer(self, it):
        """Execute one transfer; fills it.rdata / it.slverr.  Returns it."""
        await FallingEdge(self.clk)
        for _ in range(self.rng.randint(0, self.idle_max) if self.idle_max else 0):
            await FallingEdge(self.clk)
        # setup phase
        self.psel.value = 1 if self.psel_index is None else (1 << self.psel_index)
        self.penable.value = 0
        self.pwrite.value = 1 if it.write else 0
        self.paddr.value = it.addr
        self.pwdata.value = (it.data if it.write else self.rng.getrandbits(32)) & 0xFFFFFFFF
        if self.pstrb is not None:
            self.pstrb.value = it.strb if it.write else 0
        if self.pprot is not None:
            self.pprot.value = it.prot
        while True:
            en = self._en()
            await FallingEdge(self.clk)
            if en:
                break
        # access phase
        self.penable.value = 1
        guard = 0
        while True:
            # we are mid-cycle (falling edge); PREADY/PRDATA are combinational
            # and stable here, sampled before the completing rising edge
            await cocotb.triggers.ReadOnly()
            rdy = _int(self.pready, 1)
            if self._en() and rdy == 1:
                it.rdata = _int(self.prdata) if not it.write else None
                it.slverr = bool(_int(self.pslverr, 0))
                await FallingEdge(self.clk)   # passes the completing rising edge
                break
            await FallingEdge(self.clk)
            guard += 1
            if guard > 10000:
                raise TimeoutError("APB: PREADY never asserted @%03x" % it.addr)
        self.psel.value = 0
        self.penable.value = 0
        it.t_ns = cocotb.utils.get_sim_time("ns")
        return it

    # plain-cocotb helpers ----------------------------------------------------
    async def write(self, addr, data, strb=0xF):
        return await self.transfer(ApbItem(addr=addr, write=True, data=data, strb=strb))

    async def read(self, addr):
        return (await self.transfer(ApbItem(addr=addr, write=False))).rdata


# --------------------------------------------------------------------- pyuvm --
class ApbDriver(uvm_driver):
    def build_phase(self):
        self.bus = ConfigDB().get(self, "", "apb_bus")

    async def run_phase(self):
        while True:
            it = await self.seq_item_port.get_next_item()
            await self.bus.transfer(it)
            self.seq_item_port.item_done()


class ApbMonitor(uvm_monitor):
    def build_phase(self):
        self.ap = uvm_analysis_port("ap", self)
        self.bus = ConfigDB().get(self, "", "apb_bus")

    async def run_phase(self):
        b = self.bus
        while True:
            await FallingEdge(b.clk)
            await cocotb.triggers.ReadOnly()   # see the driver's writes of this edge
            sel = _int(b.psel)
            if b.psel_index is not None and sel is not None:
                sel = (sel >> b.psel_index) & 1
            if (sel == 1 and _int(b.penable) == 1 and b._en()
                    and _int(b.pready, 1) == 1):
                it = ApbItem("mon")
                it.addr = _int(b.paddr)
                it.write = _int(b.pwrite) == 1
                it.strb = _int(b.pstrb, 0xF)
                it.prot = _int(b.pprot, 0)
                if it.write:
                    it.data = _int(b.pwdata)
                else:
                    it.rdata = _int(b.prdata)
                it.slverr = bool(_int(b.pslverr, 0))
                it.t_ns = cocotb.utils.get_sim_time("ns")
                self.ap.write(it)


class ApbAgent(uvm_agent):
    """ConfigDB keys (scope = agent path): apb_bus (ApbBus), is_active (bool)."""

    def build_phase(self):
        super().build_phase()
        self.mon = ApbMonitor("mon", self)
        try:
            active = ConfigDB().get(self, "", "is_active")
        except Exception:
            active = True
        self.active = active
        if active:
            self.seqr = uvm_sequencer("seqr", self)
            self.drv = ApbDriver("drv", self)

    def connect_phase(self):
        if self.active:
            self.drv.seq_item_port.connect(self.seqr.seq_item_export)


class ApbXferSeq(uvm_sequence):
    """Single transfer.  After `await seq.start(seqr)`, seq.item holds the result."""

    def __init__(self, name="apb_xfer", addr=0, write=False, data=0, strb=0xF, prot=0):
        super().__init__(name)
        self.item = ApbItem("it", addr, write, data, strb, prot)

    async def body(self):
        await self.start_item(self.item)
        await self.finish_item(self.item)

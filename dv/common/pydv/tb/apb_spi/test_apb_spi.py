# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Specification-based APB SPI tests and pin-level reference peers."""
from collections import deque
from pathlib import Path
import os
import cocotb
import pyuvm
from cocotb.triggers import RisingEdge, ReadOnly
from magpie_dv import Covergroup, MagpieTest
from magpie_dv.agents.spi import SpiSlaveBfm, SpiMasterBfm


class SpiModel:
    def __init__(self):
        self.tx, self.rx = deque(), deque()
        self.sticky = 0
        self.busy = 0
        self.grace = 0
        self.boundary = None
        self.next_tx = False

    def status(self):
        t, r = len(self.tx), len(self.rx)
        return (t == 0) * 2 | (t == 8) * 4 | (r != 0) * 8 | (r == 8) * 16 | t << 8 | r << 16


class SpiBase(MagpieTest):
    SPEC = "ip/periph/apb_spi/regs/apb_spi.json"

    def build_model(self):
        # The runner passes a relative coverage directory into a simulator whose
        # working directory is the per-test run directory. Resolve from repo root.
        if self.cfg["cov_dir"] and not Path(self.cfg["cov_dir"]).is_absolute():
            self.cfg["cov_dir"] = str(Path(__file__).resolve().parents[5] / self.cfg["cov_dir"])
        self.model = SpiModel()
        self.slave = SpiSlaveBfm(self.dut, self.clk, self.sb)
        self.master = SpiMasterBfm(self.dut, self.clk, self.sb)
        self.cg = Covergroup("spi.modes", "SPI frame configuration")
        self.cg.point("role", {"master": 1, "slave": 0})
        self.cg.point("cpol", {"low": 0, "high": 1})
        self.cg.point("cpha", {"first": 0, "second": 1})
        self.cg.point("order", {"msb": 0, "lsb": 1})
        self.cg.point("width", {"8": 8, "16": 16, "32": 32})
        self.cg.cross("config", ["role", "cpol", "cpha", "order", "width"])
        self.cg2 = Covergroup("spi.events", "FIFO, interrupt and control observations")
        self.cg2.point("event", {x: x for x in ("empty", "full", "done", "underflow", "overflow", "txwm", "rxwm", "loop", "rxdis", "abort", "manual", "auto", "div0", "div1", "divlarge")})
        self.cg2.point("cs", {str(x): x for x in (1, 2, 4, 8, 15)})
        self.cg3 = Covergroup("spi.irq_context", "Interrupt causes by role and FIFO occupancy")
        self.cg3.point("role", {"master": 1, "slave": 0})
        self.cg3.point("level", {"empty": 0, "partial": (1, 7), "full": 8})
        self.cg3.point("cause", {"txwm": 0, "rxwm": 1, "rxovf": 2, "txunf": 3, "done": 4})
        self.cg3.cross("role_level_cause", ["role", "level", "cause"],
                       ignore=lambda bins: bins[1:] == ("empty", "rxwm"))

    def connect_model(self):
        self.ral.read_hooks["RXDATA"] = self._rx_read
        self.ral.read_hooks["STATUS"] = lambda reg, it: self._read_status(it)
        self.ral.read_hooks["INT_STAT"] = lambda reg, it: self._read_interrupt(it)
        self.ral.write_hooks["TXDATA"] = self._tx_write
        self.ral.write_hooks["FIFO_CTRL"] = self._fifo_write
        self.ral.write_hooks["INT_STAT"] = self._int_write

    def _int_stat(self):
        fifo = self.ral["FIFO_CTRL"].mirror
        return (self.model.sticky | (len(self.model.tx) <= (fifo & 15)) |
                ((len(self.model.rx) > ((fifo >> 16) & 15)) << 1))

    def _candidates(self):
        m = self.model
        states = [(len(m.tx), len(m.rx), m.sticky, m.busy)]
        if m.grace and m.boundary is not None:
            states.append(m.boundary)
        if m.grace and m.next_tx and m.tx:
            states.append((len(m.tx) - 1, len(m.rx), m.sticky, m.busy))
        fifo = self.ral["FIFO_CTRL"].mirror
        values = []
        for t, r, sticky, busy in states:
            status = busy | (t == 0) * 2 | (t == 8) * 4 | (r != 0) * 8 | (r == 8) * 16 | t << 8 | r << 16
            interrupt = sticky | (t <= (fifo & 15)) | ((r > ((fifo >> 16) & 15)) << 1)
            values.append((status, interrupt))
        return values

    def _read_status(self, it):
        expected = self.model.status() | self.model.busy
        if any((it.rdata & 0xf0f1f) == status for status, _ in self._candidates()):
            expected = it.rdata
        return expected, 0xf0f1f

    def _read_interrupt(self, it):
        expected = self._int_stat()
        if any((it.rdata & 31) == interrupt for _, interrupt in self._candidates()):
            expected = it.rdata
        return expected, 31

    def _tx_write(self, reg, it):
        self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
        self.model.next_tx = False
        if len(self.model.tx) < 8:
            self.model.tx.append(reg.mirror)
        self.model.grace = 4

    def _fifo_write(self, reg, it):
        self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
        self.model.next_tx = False
        if it.strb & 8:
            if it.data & (1 << 30):
                self.model.tx.clear()
            if it.data & (1 << 31):
                self.model.rx.clear()
        self.model.grace = 4

    def _int_write(self, reg, it):
        self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
        self.model.next_tx = False
        if it.strb & 1:
            self.model.sticky &= ~(it.data & 28)
        self.model.grace = 4

    def _rx_read(self, reg, it):
        self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
        self.model.next_tx = False
        self.model.grace = 3
        return (self.model.rx.popleft() if self.model.rx else 0, 0xffffffff)

    def drive_defaults(self):
        self.dut.sck_i.value = 0
        self.dut.mosi_i.value = 0
        self.dut.miso_i.value = 0
        self.dut.cs_n_i.value = 1

    async def post_reset(self):
        cocotb.start_soon(self.slave.run())
        cocotb.start_soon(self._frame_monitor())
        cocotb.start_soon(self._irq_checker())

    async def _frame_monitor(self):
        """Reconstruct frame boundaries and receive words from public SPI pins."""
        active = False
        prev_sck = 0
        edges = samples = word = 0
        done_delay = 0
        popped = False
        while True:
            await RisingEdge(self.clk)
            await ReadOnly()
            d = self.dut
            ctrl = self.ral["CTRL"].mirror
            enabled, master = bool(ctrl & 1), bool(ctrl & 2)
            cpol, cpha, lsb = (ctrl >> 2) & 1, (ctrl >> 3) & 1, (ctrl >> 4) & 1
            width = (8, 16, 32, 32)[(ctrl >> 8) & 3]
            selected = enabled and ((int(d.cs_n_o.value) != 15) if master else not int(d.cs_n_i.value))
            sck = int(d.sck_o.value if master else d.sck_i.value)
            if self.model.grace:
                self.model.grace -= 1
            if done_delay:
                done_delay -= 1
                if not done_delay:
                    self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
                    self.model.sticky |= 16
                    self.model.grace = 4
            if not selected and active:
                self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
                self.model.next_tx = False
                if enabled:
                    done_delay = ((self.ral["CLKDIV"].mirror & 0xffff) + 2) if master else 3
                self.model.grace = max(self.model.grace, done_delay + 4)
                edges = samples = word = 0
            if selected and not active:
                self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
                self.model.next_tx = False
                self.model.grace = 5
                prev_sck = cpol
                edges = samples = word = 0
                popped = False
                if master:
                    if self.model.tx:
                        self.model.tx.popleft()
                    popped = True
                    self.model.grace = 5
            if selected and sck != prev_sck:
                leading = sck != cpol
                if edges == 0 and not popped:
                    self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
                    self.model.next_tx = False
                    if self.model.tx:
                        self.model.tx.popleft()
                    elif not master:
                        self.model.sticky |= 8
                    popped = True
                    self.model.grace = 5 if master else 12
                if leading != bool(cpha):
                    value = int(d.mosi_o.value if master and ctrl & (1 << 16) else
                                d.miso_i.value if master else d.mosi_i.value)
                    word |= value << (samples if lsb else width - 1 - samples)
                    samples += 1
                edges += 1
                complete = edges == 2 * width if master else samples == width
                if complete:
                    self.model.boundary = (len(self.model.tx), len(self.model.rx), self.model.sticky, self.model.busy)
                    self.model.next_tx = master
                    if not ctrl & (1 << 17):
                        if len(self.model.rx) == 8:
                            self.model.sticky |= 4
                        else:
                            self.model.rx.append(word)
                    self.model.grace = max(5, 2 * ((self.ral["CLKDIV"].mirror & 0xffff) + 1) + 4 if master else 5)
                    samples = word = 0
                    popped = False
                    # In CPHA=0 the slave's final trailing edge belongs to
                    # the completed frame, not the next frame.
                    edges = -1 if not master and not cpha else 0
            self.model.busy = int(selected or (master and bool(done_delay)))
            active, prev_sck = selected, sck

    async def _irq_checker(self):
        # Track APB configuration independently of the DUT and RAL mirrors.
        ctrl, cs = 2, 1
        prev_ctrl, prev_cs_out = ctrl, 15
        cs_pipe = [1, 1]
        while True:
            await RisingEdge(self.clk)
            d = self.dut
            selected = int(d.cs_n_i.value)
            if int(d.psel.value) and int(d.penable.value) and int(d.pclken.value) and int(d.pwrite.value):
                addr, data, strobe = int(d.paddr.value) & ~3, int(d.pwdata.value), int(d.pstrb.value)
                mask = sum(255 << (8 * i) for i in range(4) if strobe & (1 << i))
                if addr == 0:
                    ctrl = (ctrl & ~mask) | (data & mask)
                elif addr == 12:
                    cs = (cs & ~mask) | (data & mask)
            cs_pipe = [selected, cs_pipe[0]]
            await ReadOnly()
            master = (ctrl & 3) == 3
            slave = (ctrl & 3) == 1
            expected = {"sck_oe": master, "mosi_oe": master,
                        "cs_n_oe": master, "miso_oe": slave and not cs_pipe[1]}
            if cs & 0x100:
                expected["cs_n_o"] = (~(cs & 15) & 15) if cs & 0x200 else 15
            elif master:
                actual_cs = int(d.cs_n_o.value)
                selected_cs = ~(cs & 15) & 15
                if actual_cs not in (15, selected_cs):
                    self.sb._err("automatic CS got 0x%x expected idle or 0x%x" % (actual_cs, selected_cs))
                # After a complete idle cycle the clock must be at CPOL.
                if actual_cs == prev_cs_out == 15 and ctrl == prev_ctrl:
                    expected["sck_o"] = (ctrl >> 2) & 1
            for name, value in expected.items():
                try:
                    actual = int(getattr(d, name).value)
                    if actual != value:
                        self.sb._err("%s got %s expected %s" % (name, actual, int(value)))
                except ValueError:
                    self.sb._err("%s is unresolved" % name)
            expected_irq = bool(self._int_stat() & self.ral["INT_EN"].mirror)
            irq_candidates = {bool(st & self.ral["INT_EN"].mirror) for _, st in self._candidates()}
            if bool(int(d.irq_o.value)) not in irq_candidates:
                self.sb._err("irq_o got %d expected %d (predicted INT_STAT=0x%x)" %
                             (int(d.irq_o.value), expected_irq, self._int_stat()))
            for name in ("sck_o", "mosi_o", "miso_o", "cs_n_o", "irq_o"):
                try:
                    int(getattr(d, name).value)
                except ValueError:
                    self.sb._err("%s is unresolved" % name)
            prev_ctrl, prev_cs_out = ctrl, int(d.cs_n_o.value)

    async def eq(self, name, got, expected, mask=0xffffffff):
        if (got & mask) != (expected & mask):
            self.sb._err("%s got 0x%x expected 0x%x mask 0x%x" % (name, got, expected, mask))

    async def status(self):
        await self.cycles(5)
        await self.eq("STATUS", await self.ral.read("STATUS"), self.model.status(), 0xf0f1e)

    async def irq(self, expected, mask=31):
        await self.cycles(5)
        st = await self.ral.read("INT_STAT")
        await self.eq("INT_STAT", st, expected, mask)
        # Record each asserted cause against the relevant FIFO occupancy.
        role = (self.ral["CTRL"].mirror >> 1) & 1
        for cause in range(5):
            if st & (1 << cause):
                level = len(self.model.rx) if cause in (1, 2) else len(self.model.tx)
                self.cg3.sample(role=role, level=level, cause=cause)
        en = self.ral["INT_EN"].mirror
        await self.eq("irq", int(self.dut.irq_o.value), bool(st & en))

    async def tx(self, value):
        await self.ral.write("TXDATA", value)
        await self.cycles(4)

    async def flush(self):
        await self.ral.write("FIFO_CTRL", 0xc0000000)
        await self.cycles(5)

    async def master_frame(self, cpol, cpha, lsb, width, div=2, sel=1, loop=False, rxdis=False):
        ctrl = 3 | cpol << 2 | cpha << 3 | lsb << 4 | {8: 0, 16: 1, 32: 2}[width] << 8 | loop << 16 | rxdis << 17
        mask = (1 << width) - 1
        tx, response = self.rng.getrandbits(width), self.rng.getrandbits(width)
        await self.ral.write("CTRL", ctrl & ~1)
        await self.flush()
        await self.ral.write("CLKDIV", div)
        await self.ral.write("CS", sel)
        self.slave.configure(cpol, cpha, lsb, width, (sel & -sel).bit_length() - 1, div)
        self.slave.tx.clear()
        self.slave.tx.append(response)
        start = len(self.slave.rx)
        edge_start = len(self.slave.edges)
        cs_start = len(self.slave.cs_history)
        await self.tx(tx)
        self.sb.expect("spi.mosi", tx)
        # Deliberate fault injection for the documented checker self-test.
        self.slave.expected.append(tx ^ (1 if os.getenv("SPI_CHECKER_INJECT") else 0))
        await self.ral.write("CTRL", ctrl)
        await self.cycles((2 * width + 8) * (div + 1) + 20)
        if len(self.slave.rx) > start:
            self.sb.observe("spi.mosi", self.slave.rx[start])
        if not rxdis:
            await self.ral.read("RXDATA")
        await self.status()
        edges = self.slave.edges[edge_start:]
        await self.eq("automatic selected CS", int((~sel & 15) in self.slave.cs_history[cs_start:]), 1)
        await self.eq("automatic released CS", int(self.dut.cs_n_o.value), 15)
        await self.eq("SCK edge count", len(edges), 2 * width)
        for a, b in zip(edges, edges[1:]):
            await self.eq("SCK half period", b - a, div + 1)
        self.cg.sample(role=1, cpol=cpol, cpha=cpha, order=lsb, width=width)
        self.cg2.sample(event="auto", cs=sel)

    async def slave_frames(self, cpol, cpha, lsb, width, n=1, preload=True):
        ctrl = 1 | cpol << 2 | cpha << 3 | lsb << 4 | {8: 0, 16: 1, 32: 2}[width] << 8
        await self.ral.write("CTRL", 0)
        await self.flush()
        await self.ral.write("INT_STAT", 28)
        words = [self.rng.getrandbits(width) for _ in range(n)]
        responses = [self.rng.getrandbits(width) for _ in range(n)] if preload else [0] * n
        for w in responses if preload else []:
            await self.tx(w)
        await self.ral.write("CTRL", ctrl)
        for w in responses:
            self.sb.expect("spi.miso", w)
        observed = await self.master.transfer(words, width, cpol, cpha, lsb, expected=responses)
        for w in observed:
            self.sb.observe("spi.miso", w)
        for _ in range(min(n, 8)):
            await self.ral.read("RXDATA")
        await self.status()
        self.cg.sample(role=0, cpol=cpol, cpha=cpha, order=lsb, width=width)


@pyuvm.test()
class spi_regs(SpiBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=("CTRL", "FIFO_CTRL"))
        await self.reg_strobe_check(exclude=("CTRL", "FIFO_CTRL"))
        await self.unmapped_check(16)


@pyuvm.test()
class spi_master_modes(SpiBase):
    async def body(self):
        for cpol in range(2):
            for cpha in range(2):
                for lsb in range(2):
                    for width in (8, 16, 32):
                        await self.master_frame(cpol, cpha, lsb, width)


@pyuvm.test()
class spi_slave_modes(SpiBase):
    async def body(self):
        for cpol in range(2):
            for cpha in range(2):
                for lsb in range(2):
                    for width in (8, 16, 32):
                        await self.slave_frames(cpol, cpha, lsb, width)


@pyuvm.test()
class spi_master_cs(SpiBase):
    async def body(self):
        for sel in (1, 2, 4, 8, 15):
            await self.master_frame(0, 0, 0, 8, sel=sel)
            await self.ral.write("CS", sel | 0x300)
            await self.cycles(2)
            await self.eq("manual CS", int(self.dut.cs_n_o.value), (~sel) & 15)
            self.cg2.sample(event="manual", cs=sel)
            await self.ral.write("CS", sel | 0x100)
            await self.cycles(2)
            await self.eq("manual CS deassert", int(self.dut.cs_n_o.value), 15)
        # Preload bursts in both phases and keep CS asserted between frames.
        for phase in (0, 1):
            await self.burst(phase)

    async def burst(self, phase):
        await self.ral.write("CTRL", 2)
        await self.flush()
        await self.ral.write("CLKDIV", 3)
        await self.ral.write("CS", 1)
        self.slave.configure(cpha=phase, width=8, div=3)
        words = [self.rng.getrandbits(8) for _ in range(3)]
        replies = [self.rng.getrandbits(8) for _ in range(3)]
        self.slave.tx.clear()
        self.slave.tx.extend(replies)
        for word in words:
            await self.tx(word)
            self.sb.expect("spi.mosi", word)
            self.slave.expected.append(word)
        first = len(self.slave.rx)
        cs_start = len(self.slave.cs_history)
        await self.ral.write("CTRL", 3 | phase << 3)
        await self.cycles(400)
        for word in self.slave.rx[first:]:
            self.sb.observe("spi.mosi", word)
        history = self.slave.cs_history[cs_start:]
        active = [i for i, v in enumerate(history) if v == 14]
        if not active or any(v != 14 for v in history[active[0]:active[-1] + 1]):
            self.sb._err("automatic CS did not stay asserted during burst")
        for _ in replies:
            await self.ral.read("RXDATA")
        await self.status()


@pyuvm.test()
class spi_clkdiv(SpiBase):
    async def body(self):
        for div, event in ((0, "div0"), (1, "div1"), (7, "divlarge")):
            await self.master_frame(0, 0, 0, 8, div=div)
            self.cg2.sample(event=event)


@pyuvm.test()
class spi_slave_underflow_overflow(SpiBase):
    async def body(self):
        await self.ral.write("INT_EN", 28)
        await self.slave_frames(0, 0, 0, 8, n=9, preload=False)
        await self.irq(29)
        self.cg2.sample(event="underflow")
        self.cg2.sample(event="overflow")
        self.cg2.sample(event="done")
        await self.ral.write("INT_STAT", 28)
        await self.irq(1)


@pyuvm.test()
class spi_watermarks(SpiBase):
    async def body(self):
        await self.ral.write("INT_EN", 3)
        await self.irq(1)
        self.cg2.sample(event="empty")
        self.cg2.sample(event="txwm")
        for i in range(9):
            await self.tx(i)
        await self.status()
        await self.irq(0)
        self.cg2.sample(event="full")
        await self.ral.write("FIFO_CTRL", 8)
        await self.irq(1)
        await self.flush()
        await self.slave_frames(0, 0, 0, 8, n=1)
        # slave_frames drains RX; exercise RX watermark before draining separately.
        await self.ral.write("FIFO_CTRL", 1 << 16)
        await self.ral.write("CTRL", 1)
        await self.master.transfer([0x5a, 0xa5])
        await self.irq(3, 3)
        self.cg2.sample(event="rxwm")
        await self.ral.read("RXDATA")
        await self.irq(1, 3)
        await self.ral.read("RXDATA")


@pyuvm.test()
class spi_loop_rxdis(SpiBase):
    async def body(self):
        await self.master_frame(0, 0, 0, 8, loop=True)
        self.cg2.sample(event="loop")
        await self.master_frame(0, 0, 0, 8, rxdis=True)
        self.cg2.sample(event="rxdis")


@pyuvm.test()
class spi_irq_context(SpiBase):
    async def body(self):
        # Generate real sticky events, then retain them while software changes
        # role and drains/fills the FIFOs. RXWM cannot assert at RX level zero.
        await self.ral.write("CTRL", 0)
        await self.flush()
        await self.ral.write("FIFO_CTRL", 8)
        await self.ral.write("INT_STAT", 28)
        await self.ral.write("INT_EN", 31)
        await self.ral.write("CTRL", 1)
        words = list(range(9))
        await self.master.transfer(words, expected=[0] * 9)
        for remaining in (8, 4, 0):
            while len(self.model.rx) > remaining:
                await self.ral.read("RXDATA")
            for role in (0, 1):
                await self.ral.write("CTRL", role << 1)
                await self.irq(31 if remaining else 29)
        for level in (1, 8):
            while len(self.model.tx) < level:
                await self.tx(self.rng.getrandbits(8))
            for role in (0, 1):
                await self.ral.write("CTRL", role << 1)
                await self.irq(29)


@pyuvm.test()
class spi_enable_abort(SpiBase):
    async def body(self):
        await self.ral.write("CLKDIV", 20)
        await self.tx(0x12345678)
        await self.ral.write("CTRL", 0x203)
        await self.cycles(25)
        await self.ral.write("CTRL", 0x202)
        await self.cycles(5)
        await self.eq("abort output enable", int(self.dut.sck_oe.value), 0)
        await self.eq("abort busy", await self.ral.read("STATUS"), 0, 1)
        self.cg2.sample(event="abort")


@pyuvm.test()
class spi_rand(SpiBase):
    async def body(self):
        for _ in range(12 * self.cfg["scale"]):
            await self.master_frame(self.rng.randrange(2), self.rng.randrange(2), self.rng.randrange(2), self.rng.choice((8, 16, 32)), div=self.rng.randint(1, 5))

@pyuvm.test()
class spi_event_boundaries(SpiBase):
    async def body(self):
        await self.ral.write("CTRL", 2)
        await self.ral.write("CLKDIV", 7)
        await self.ral.write("INT_EN", 31)
        self.slave.configure(width=8, div=7)
        self.slave.tx.extend((0x34, 0x56))
        await self.tx(0x12)
        await self.tx(0x78)
        await self.ral.write("CTRL", 3)
        for _ in range(50):
            await self.ral.read("STATUS")
            await self.ral.read("INT_STAT")
        await self.cycles(300)
        await self.ral.read("RXDATA")
        await self.ral.read("RXDATA")
        await self.status()
        await self.irq(17)

@pyuvm.test()
class spi_slave_event_boundaries(SpiBase):
    async def body(self):
        await self.ral.write("CTRL", 0)
        await self.ral.write("INT_EN", 31)
        await self.tx(0x39)
        await self.ral.write("CTRL", 1)
        transfer = cocotb.start_soon(self.master.transfer([0x51, 0xa2], expected=[0x39, 0]))
        for _ in range(70):
            await self.ral.read("STATUS")
            await self.ral.read("INT_STAT")
        await transfer
        await self.cycles(8)
        await self.ral.read("RXDATA")
        await self.ral.read("RXDATA")
        await self.irq(25)

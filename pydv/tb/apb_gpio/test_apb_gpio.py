# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""apb_gpio -- pyuvm environment (reference example for the other IPs).

Reference model: cycle-accurate at the register boundary.  Every rising edge
it (1) computes interrupt set events from the PRE-edge synchronizer state and
configuration, (2) applies the APB writes that complete on this edge, (3)
advances the 2-flop input synchronizer, then checks gpio_o / gpio_oe / irq_o.
Register reads of DIN and IS are checked through RAL read hooks.
"""
import pyuvm
from cocotb.triggers import ReadOnly, RisingEdge
import cocotb

from magpie_dv import Covergroup, MagpieTest
from magpie_dv.agents.gpio import GpioPins

M32 = 0xFFFFFFFF


def _bm(strb):
    return sum(0xFF << (8 * i) for i in range(4) if strb >> i & 1)


class GpioModel:
    def __init__(self, test):
        self.t = test
        self.dout = self.oe = self.ie = self.itype = self.iboth = self.is_ = 0
        self.ipol = M32
        self.s1 = self.din = self.din_d = 0
        self.pending = []           # writes completing on the next rising edge
        self.cov_set = []

    # called from the RAL predictor at the falling edge before the completing edge
    def on_write(self, reg, it):
        bm = _bm(it.strb)
        self.pending.append((reg.name, it.data & bm, bm))

    def is_set(self):
        rise = self.din & ~self.din_d & M32
        fall = ~self.din & self.din_d & M32
        edge = (self.iboth & (rise | fall)) | (~self.iboth & self.ipol & rise) | \
               (~self.iboth & ~self.ipol & fall)
        lvl = ~(self.din ^ self.ipol) & M32
        return ((self.itype & edge) | (~self.itype & lvl)) & M32

    def edge(self, pin_now):
        st = self.is_set()
        w1c = 0
        regmap = {"OE": "oe", "IE": "ie", "ITYPE": "itype", "IPOL": "ipol", "IBOTH": "iboth"}
        for name, d, bm in self.pending:
            if name == "DOUT":
                self.dout = (self.dout & ~bm) | d          # only strobed byte lanes
            elif name == "DOUT_SET":
                self.dout |= d
            elif name == "DOUT_CLR":
                self.dout &= ~d
            elif name == "DOUT_TGL":
                self.dout ^= d
            elif name in regmap:
                a = regmap[name]
                setattr(self, a, (getattr(self, a) & ~bm) | d)
            elif name == "IS":
                w1c |= d
        self.is_ = ((self.is_ & ~w1c) | st) & M32
        self.pending = []
        self.din_d, self.din, self.s1 = self.din, self.s1, pin_now
        return st


class GpioBase(MagpieTest):
    SPEC = "ip/periph/apb_gpio/regs/apb_gpio.yaml"

    def build_model(self):
        self.pins = GpioPins(self.dut, self.clk)
        self.model = GpioModel(self)
        self.cg = Covergroup("gpio.func", "GPIO functional coverage")
        mode_bins = {"lvl_low": 0, "lvl_high": 1, "fall": 2, "rise": 3, "both": 4}
        self.cg.point("mode", mode_bins)
        self.cg.point("pin", {"p%02d" % b: b for b in range(32)})
        self.cg.point("pingrp", {"g%d" % g: (8 * g, 8 * g + 7) for g in range(4)}, key="pin")
        self.cg.cross("mode_x_grp", ["mode", "pingrp"])
        self.cg2 = Covergroup("gpio.ops", "output ops / irq behaviour")
        self.cg2.point("op", {"dout": "DOUT", "set": "DOUT_SET", "clr": "DOUT_CLR",
                              "tgl": "DOUT_TGL", "oe": "OE"})
        self.cg2.point("strb", {"full": 0xF, "partial": (1, 0xE)})
        self.cg2.cross("op_x_strb", ["op", "strb"])
        self.cg2.point("irq", {"rise": "rise", "fall": "fall"})
        self.cg2.point("w1c", {"clr_inactive": "inactive", "clr_while_level": "level"})

    def connect_model(self):
        r = self.ral
        for n in ("DOUT", "DOUT_SET", "DOUT_CLR", "DOUT_TGL", "OE", "IE", "ITYPE",
                  "IPOL", "IBOTH", "IS"):
            r.write_hooks[n] = self._wr
        r.read_hooks["DIN"] = lambda reg, it: (self.model.din, M32)
        r.read_hooks["IS"] = lambda reg, it: (self.model.is_, M32)
        r.read_hooks["DOUT"] = lambda reg, it: (self.model.dout, M32)
        r.set_volatile("DOUT.VAL")

    def _wr(self, reg, it):
        self.model.on_write(reg, it)
        if reg.name in ("DOUT", "DOUT_SET", "DOUT_CLR", "DOUT_TGL", "OE"):
            self.cg2.sample(op=reg.name, strb=it.strb)
        if reg.name == "IS":
            lvl_active = ~self.model.itype & ~(self.model.din ^ self.model.ipol) & it.data
            self.cg2.sample(w1c="level" if lvl_active & M32 else "inactive")

    async def post_reset(self):
        cocotb.start_soon(self._checker())

    def drive_defaults(self):
        self.dut.gpio_i.value = 0

    async def _checker(self):
        prev_irq = 0
        m = self.model
        while True:
            await RisingEdge(self.clk)
            await ReadOnly()
            st = m.edge(int(self.dut.gpio_i.value))
            if st:
                for b in range(32):
                    if st >> b & 1:
                        mode = (4 if m.iboth >> b & 1 else (2 | (m.ipol >> b & 1))) \
                            if m.itype >> b & 1 else (m.ipol >> b & 1)
                        self.cg.sample(mode=mode, pin=b)
            o, oe = self.pins.outputs()
            irq = int(self.dut.irq_o.value)
            if o != m.dout:
                self.sb._err("gpio_o 0x%08x expected 0x%08x" % (o, m.dout))
            if oe != m.oe:
                self.sb._err("gpio_oe 0x%08x expected 0x%08x" % (oe, m.oe))
            exp_irq = 1 if (m.is_ & m.ie) else 0
            if irq != exp_irq:
                self.sb._err("irq_o %d expected %d (IS=%08x IE=%08x)" % (irq, exp_irq, m.is_, m.ie))
            if irq != prev_irq:
                self.cg2.sample(irq="rise" if irq else "fall")
            prev_irq = irq
            if len(self.sb.errors) > 20:
                return

    async def drain(self):
        await self.cycles(5)


@pyuvm.test()
class gpio_regs(GpioBase):
    """Reset values, RW bit-bash, byte strobes, unmapped PSLVERR."""

    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=("IE",))
        await self.reg_strobe_check(exclude=("IE",))
        await self.unmapped_check(16)
        await self.reg_reset_check()


@pyuvm.test()
class gpio_out(GpioBase):
    """Random DOUT / SET / CLR / TGL / OE writes with random byte strobes."""

    async def body(self):
        regs = ["DOUT", "DOUT_SET", "DOUT_CLR", "DOUT_TGL", "OE"]
        for _ in range(150 * self.cfg["scale"]):
            n = self.rng.choice(regs)
            strb = 0xF if self.rng.random() < 0.6 else self.rng.randint(1, 0xE)
            await self.ral.write(n, self.rng.getrandbits(32), strb)
            if self.rng.random() < 0.3:
                await self.ral.read(self.rng.choice(["DOUT", "OE", "DIN"]))


@pyuvm.test()
class gpio_irq(GpioBase):
    """Random interrupt configuration + random pin activity + W1C service."""

    async def body(self):
        rng = self.rng
        for rnd in range(6 * self.cfg["scale"]):
            await self.ral.write("IE", 0)
            await self.ral.write("ITYPE", rng.getrandbits(32))
            await self.ral.write("IPOL", rng.getrandbits(32))
            await self.ral.write("IBOTH", rng.getrandbits(32))
            await self.ral.write("IS", M32)
            await self.ral.write("IE", rng.getrandbits(32))
            act = cocotb.start_soon(self.pins.random_activity(rng, 400, rng.choice([0.02, 0.1, 0.3])))
            for _ in range(25):
                await self.cycles(rng.randint(1, 20))
                v = await self.ral.read("IS")
                if v is not None and rng.random() < 0.7:
                    await self.ral.write("IS", v if rng.random() < 0.7 else rng.getrandbits(32))
                if rng.random() < 0.2:
                    await self.ral.read("DIN")
            await act
        await self.ral.write("IE", 0)


@pyuvm.test()
class gpio_all_pins(GpioBase):
    """Directed: every pin in every interrupt mode (closes mode x pin)."""

    async def body(self):
        for mode in range(5):
            itype = 0 if mode < 2 else M32
            ipol = M32 if mode in (1, 3) else 0
            iboth = M32 if mode == 4 else 0
            # level-low mode: pins idle low would fire immediately; idle high instead
            await self.cycles(1)
            self.pins.drive(M32 if mode == 0 else 0)
            await self.cycles(4)
            await self.ral.write("ITYPE", itype)
            await self.ral.write("IPOL", ipol)
            await self.ral.write("IBOTH", iboth)
            await self.ral.write("IS", M32)
            await self.ral.write("IE", M32)
            for b in range(32):
                await self.cycles(1)
                self.pins.drive(self.pins.value ^ (1 << b))
                await self.cycles(4)
                self.pins.drive(self.pins.value ^ (1 << b))
                await self.cycles(4)
                await self.ral.read("IS")
                await self.ral.write("IS", 1 << b)
            await self.ral.write("IE", 0)
            await self.ral.write("IS", M32)

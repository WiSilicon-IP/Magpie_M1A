# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Register model ("RAL-like") built straight from the regtool source of truth
(ip/<...>/regs/<ip>.yaml or .json) through regtool.build_model(), so the DV
model can never drift from the RTL generator.

    ral = RegModel.from_spec("ip/periph/apb_uart/regs/apb_uart.yaml")
    ral.bind(access)            # anything with: async transfer(ApbItem)
    await ral.write("CTRL", 0x0F)
    v = await ral.read("STATUS")
    await ral.write_fields("CTRL", TXEN=1, RXEN=1)
    ral.predict(item)           # called by the predictor for EVERY bus transfer

Mirror / check semantics per access type (regtool ACCESS table):
    RW, WO, W1S   storage; mirror follows SW writes (byte strobes honoured)
    W1C           storage; SW write-1 clears mirror bits; HW may set -> volatile
    RO const      ('value:' in spec) always checked
    RO hw         volatile (not checked) unless an IP model registers a hook
    W1P           no storage, reads back 0 (checked)
    WO            not SW-readable, reads back 0 (checked)
Fields marked volatile are excluded from the automatic read compare.  An IP
reference model refines this by (a) set_volatile()/clear_volatile(),
(b) read hooks returning (expected, mask) for the volatile part, and
(c) write hooks that see every write (e.g. TXDATA -> expected serial frame).
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(_ROOT, "ip", "common", "regs"))
import regtool  # noqa: E402

from .apb import ApbItem  # noqa: E402


class RegAccessError(Exception):
    pass


class Field:
    def __init__(self, reg, f):
        self.reg = reg
        self.name = f["name"]
        self.lo, self.hi, self.width, self.mask = f["lo"], f["hi"], f["width"], f["mask"]
        self.access = f["access"]
        self.reset = f["reset"]
        self.const = f["value"]
        self.enum = {e["name"]: e["value"] for e in f["enum"]}
        self.desc = f["desc"]
        has_storage, readable, _ = regtool.ACCESS[self.access]
        self.readable = readable
        if self.access == "RO":
            self.volatile = self.const is None
        else:
            self.volatile = self.access in ("W1C",) or f.get("hwwe", False)
        if self.access == "RO" and self.const is not None:
            self.reset_val = self.const
        elif has_storage:
            self.reset_val = self.reset
        elif f.get("ro_reset"):
            self.reset_val = self.reset
        else:
            self.reset_val = 0

    def get(self, regval):
        return (regval & self.mask) >> self.lo

    def put(self, regval, v):
        return (regval & ~self.mask) | ((v << self.lo) & self.mask)

    def __repr__(self):
        return "%s.%s[%d:%d]%s" % (self.reg.name, self.name, self.hi, self.lo, self.access)


class Reg:
    def __init__(self, model, r):
        self.model = model
        self.name = r["name"]
        self.offset = r["offset"]
        self.desc = r["desc"]
        self.swmod, self.swacc, self.wprot = r["swmod"], r["swacc"], r["wprot"]
        self.fields = [Field(self, f) for f in r["fields"]]
        self.fmap = {f.name: f for f in self.fields}
        self.reset_val = 0
        for f in self.fields:
            self.reset_val |= (f.reset_val << f.lo) & f.mask
        self.mirror = self.reset_val
        self.n_wr = 0
        self.n_rd = 0

    @property
    def addr(self):
        return self.model.base + self.offset

    def field(self, name):
        return self.fmap[name.upper()]

    def check_mask(self):
        """bits compared on a read: readable, non-volatile, plus unreadable (=0)"""
        m = 0
        for f in self.fields:
            if not f.readable or not f.volatile:
                m |= f.mask
        return m

    def expected_read(self):
        v = 0
        for f in self.fields:
            if f.readable:
                v |= self.mirror & f.mask
        return v

    def write_mask(self):
        return sum(f.mask for f in self.fields
                   if f.access in ("RW", "WO", "W1C", "W1S", "W1P"))

    def predict_write(self, data, strb):
        bm = 0
        for i in range(4):
            if strb >> i & 1:
                bm |= 0xFF << (8 * i)
        if self.wprot and self.model.wprot():
            return
        m = self.mirror
        for f in self.fields:
            fm = f.mask & bm
            if f.access in ("RW", "WO"):
                m = (m & ~fm) | (data & fm)
            elif f.access == "W1S":
                m |= data & fm
            elif f.access == "W1C":
                m &= ~(data & fm)
        self.mirror = m

    def __repr__(self):
        return "%s@%03x" % (self.name, self.offset)


class RegModel:
    def __init__(self, spec_model, base=0):
        self.spec = spec_model
        self.name = spec_model["name"]
        self.base = base
        self.pslverr_unmapped = spec_model["pslverr_unmapped"]
        self.addr_bits = spec_model["addr_bits"]
        self.regs = [Reg(self, r) for r in spec_model["regs"]]
        self.by_name = {r.name: r for r in self.regs}
        self.by_off = {r.offset: r for r in self.regs}
        self.access = None
        self.read_hooks = {}       # REG -> fn(reg, item) -> (exp, mask) | None
        self.write_hooks = {}      # REG -> fn(reg, item)
        self.any_hooks = []        # fn(item) for every transfer (after mirror update)
        self.wprot = lambda: False  # IP model overrides (e.g. WDT LOCK)
        self.errors = []
        self.checks = 0
        self.log = None

    @classmethod
    def from_spec(cls, path, base=0):
        if not os.path.isabs(path):
            path = os.path.join(_ROOT, path)
        return cls(regtool.build_model(regtool.load_yaml(path)), base)

    # ------------------------------------------------------------------ setup
    def bind(self, access):
        """access: object with `async transfer(ApbItem)` (e.g. RalSeqAdapter)."""
        self.access = access

    def reg(self, name):
        return self.by_name[name.upper()]

    def __getitem__(self, name):
        return self.reg(name)

    def set_volatile(self, path, vol=True):
        r, f = path.upper().split(".")
        self.reg(r).field(f).volatile = vol

    def reset(self):
        for r in self.regs:
            r.mirror = r.reset_val

    # ------------------------------------------------------------ front door
    async def write(self, name, value, strb=0xF):
        r = self.reg(name)
        r.n_wr += 1
        it = await self.access.transfer(ApbItem(addr=r.addr, write=True,
                                                data=value & 0xFFFFFFFF, strb=strb))
        return it

    async def read(self, name):
        r = self.reg(name)
        r.n_rd += 1
        it = await self.access.transfer(ApbItem(addr=r.addr, write=False))
        return it.rdata

    async def write_fields(self, name, **fields):
        """read-modify-write against the mirror (no bus read)."""
        r = self.reg(name)
        v = r.mirror
        for k, x in fields.items():
            f = r.field(k)
            if isinstance(x, str):
                x = f.enum[x]
            v = f.put(v, x)
        return await self.write(name, v)

    async def read_field(self, name, field):
        return self.reg(name).field(field).get(await self.read(name))

    async def raw(self, offset, write=False, data=0, strb=0xF):
        return await self.access.transfer(ApbItem(addr=self.base + offset, write=write,
                                                  data=data, strb=strb))

    # ------------------------------------------------------------- predictor
    def _err(self, msg):
        self.errors.append(msg)
        if self.log:
            self.log.error(msg)

    def predict(self, it):
        """Update mirror / check read data for one monitored transfer."""
        off = (it.addr - self.base) & ((1 << self.addr_bits) - 1)
        r = self.by_off.get(off & ~3)
        self.checks += 1
        if r is None:
            if self.pslverr_unmapped and not it.slverr:
                self._err("unmapped offset 0x%03x: expected PSLVERR" % off)
            for h in self.any_hooks:
                h(it)
            return
        if it.slverr:
            self._err("%s: unexpected PSLVERR on %s" % (r.name, it))
        if it.write:
            r.predict_write(it.data, it.strb)
            h = self.write_hooks.get(r.name)
            if h:
                h(r, it)
        else:
            if it.rdata is None:
                self._err("%s: read returned X/Z" % r.name)
            else:
                mask = r.check_mask()
                exp = r.expected_read() & mask
                h = self.read_hooks.get(r.name)
                if h:
                    res = h(r, it)
                    if res is not None:
                        e2, m2 = res
                        exp = (exp & ~m2) | (e2 & m2)
                        mask |= m2
                if (it.rdata & mask) != exp:
                    self._err("%s: read 0x%08x expected 0x%08x (mask 0x%08x) @%sns"
                              % (r.name, it.rdata, exp, mask, it.t_ns))
                # keep mirror of readable volatile bits in sync with HW
                vol = sum(f.mask for f in r.fields if f.volatile and f.readable)
                r.mirror = (r.mirror & ~vol) | (it.rdata & vol)
        for h in self.any_hooks:
            h(it)

    def unmapped_offsets(self, n=8, rng=None):
        import random
        rng = rng or random.Random(1)
        out = []
        top = 1 << self.addr_bits
        while len(out) < n:
            o = rng.randrange(0, top, 4)
            if o not in self.by_off:
                out.append(o)
        return out

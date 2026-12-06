# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""AXI-to-APB bridge environment and transaction-level reference model."""
import cocotb
import pyuvm
import random
from cocotb.triggers import FallingEdge, ReadOnly
from magpie_dv import MagpieTest, Covergroup
from magpie_dv.env import ip_config
from magpie_dv.cov import CoverageDB
from magpie_dv.scoreboard import Scoreboard
from magpie_dv.agents.axi4 import Axi4Manager


def addresses(addr, count, size, burst):
    step = 1 << size
    mask = count * step - 1
    for _ in range(count):
        yield addr
        if burst == 1:
            addr = (addr & ~(step - 1)) + step
        elif burst == 2:
            addr = (addr & ~mask) | (((addr & ~(step - 1)) + step) & mask)


class BridgeBase(MagpieTest):
    CLK, RST, SPEC = 'clk', 'rst_n', None

    def build_phase(self):
        # MagpieTest's APB requester owns DUT outputs; this bridge is an APB master.
        self.dut = cocotb.top
        self.cfg = ip_config()
        self.rng = random.Random(self.cfg['seed'])
        self.clk = self.dut.clk
        self.rstn = self.dut.rst_n
        self.ral = None
        CoverageDB.clear()
        self.sb = Scoreboard('sb', self.logger)
        self.axi = Axi4Manager(self.dut, self.clk, self.rng)
        self.mem = {}
        self.ref = {}
        self.errors = set()
        self.response_expected = {"b": [], "r": []}
        self.wait_max = 0
        self.wait_min = 0
        self.cg = Covergroup('bridge.transactions', 'AXI and APB bridge behavior')
        self.cg.point('burst', {'fixed': 0, 'incr': 1, 'wrap': 2})
        self.cg.point('direction', {'read': 0, 'write': 1})
        self.cg.cross('burst_x_direction', ['burst', 'direction'])
        self.cg.point('response', {'okay': 0, 'slverr': 2, 'decerr': 3})
        self.cg.cross('response_x_direction', ['response', 'direction'])
        self.cg.point('size', {'byte': 0, 'halfword': 1, 'word': 2})
        self.cg.point('length', {'single': 1, 'short': (2, 15), 'long': (16, 255), 'maximum': 256})
        self.cg.point('slot', {str(i): i for i in range(8)})
        self.cg.point('wait', {'zero': 0, 'one_or_more': (1, 20)})
        self.cg.point('strobe', {'zero': 0, 'partial': (1, 14), 'full': 15})
        self.cg.point('pclken', {'disabled': 0, 'enabled': 1})
        self.cg.point('completed_direction', {'read': 0, 'write': 1})
        self.cg.point('completed_wait', {'immediate': 0, 'waited': 1})
        self.cg.cross('direction_x_actual_wait', ['completed_direction', 'completed_wait'])
        self.cg.point('completed_error', {'okay': 0, 'slverr': 1})
        self.cg.cross('direction_x_wait_x_error',
                      ['completed_direction', 'completed_wait', 'completed_error'])
        self.cg.point('backpressure', {'none': 0, 'delayed': (1, 20)})

    def connect_phase(self):
        pass

    def drive_defaults(self):
        d = self.dut
        d.pclken.value = 1
        d.prdata.value = 0
        d.pready.value = 0
        d.pslverr.value = 0

    async def post_reset(self):
        cocotb.start_soon(self.completer())

    async def completer(self):
        d = self.dut
        pending = None
        wait = 0
        previous = None
        disabled_apb = None
        waited = False
        stalled = {}
        while True:
            await FallingEdge(self.clk)
            if self.cfg['pclken'] == 'random':
                d.pclken.value = int(self.rng.random() < 0.65)
            sel = int(d.psel.value)
            enable = int(d.penable.value)
            addr = int(d.paddr.value)
            wr = int(d.pwrite.value)
            data = int(d.pwdata.value)
            strobe = int(d.pstrb.value)
            prot = int(d.pprot.value)
            if sel and not enable and pending is None:
                pending = (sel, addr, wr, data, strobe, prot)
                wait = self.rng.randint(self.wait_min, self.wait_max)
                waited = wait > 0
                self.cg.sample(wait=wait)
            slot = sel.bit_length() - 1 if sel else 0
            d.prdata.value = (self.mem.get(addr, 0) << (32 * slot)) if sel else 0
            d.pslverr.value = (sel if addr in self.errors else 0)
            d.pready.value = (sel if wait == 0 else 0)
            await ReadOnly()
            en = int(d.pclken.value)
            if not int(d.rst_n.value):
                if (int(d.psel.value) or int(d.penable.value) or
                        int(self.axi.sig('bvalid').value) or int(self.axi.sig('rvalid').value)):
                    self.sb._err('bridge active during reset')
                pending = previous = disabled_apb = None
                stalled.clear()
                continue
            self.cg.sample(pclken=en)
            if int(self.axi.sig('awready').value) and int(self.axi.sig('arready').value):
                self.sb._err('bridge accepted read and write addresses together')
            for channel, fields in (('b', ('id', 'resp')), ('r', ('id', 'data', 'resp', 'last'))):
                valid = int(self.axi.sig(channel + 'valid').value)
                ready = int(self.axi.sig(channel + 'ready').value)
                payload = tuple(int(self.axi.sig(channel + f).value) for f in fields) if valid else None
                if valid:
                    queue = self.response_expected[channel]
                    if not queue:
                        self.sb._err('Unexpected AXI %s response' % channel.upper())
                    elif payload != queue[0]:
                        self.sb._err('AXI %s response expected %r got %r' %
                                     (channel.upper(), queue[0], payload))
                    if queue and ready:
                        queue.pop(0)
                if channel in stalled and (not valid or payload != stalled[channel]):
                    self.sb._err('AXI %s response changed while stalled' % channel.upper())
                if valid and not ready:
                    stalled[channel] = payload
                else:
                    stalled.pop(channel, None)
            cur = (sel, addr, wr, data, strobe, prot)
            if en and previous is not None:
                psel, penable, pready, payload = previous
                if psel and not penable and (not sel or not enable or cur != payload):
                    self.sb._err('APB setup not followed by stable access')
                if psel and penable and not pready and (not sel or not enable or cur != payload):
                    self.sb._err('APB access changed during wait')
                if psel and penable and pready and enable:
                    self.sb._err('APB PENABLE remained high after completion')
            if disabled_apb is not None and (cur, enable) != disabled_apb:
                self.sb._err('APB active transfer changed across a disabled clock edge')
            disabled_apb = (cur, enable) if sel and not en else None
            if enable and not sel:
                self.sb._err('APB PENABLE asserted without PSEL')
            if sel and sel & (sel - 1):
                self.sb._err('APB PSEL is not one-hot')
            if enable and sel:
                cur = (sel, addr, wr, data, strobe, prot)
                if pending is None:
                    self.sb._err('APB access without setup')
                elif cur != pending:
                    self.sb._err('APB request changed after setup or during wait')
                if not wr and strobe:
                    self.sb._err('APB read has nonzero strobe')
                if en and wait:
                    wait -= 1
                elif en:
                    self.cg.sample(completed_direction=wr, completed_wait=int(waited),
                                   completed_error=int(addr in self.errors))
                    self.sb.observe('apb', (slot, addr, wr, data if wr else 0, strobe, prot))
                    if wr:
                        mask = sum(0xff << (8*i) for i in range(4) if strobe & (1 << i))
                        self.mem[addr] = (self.mem.get(addr, 0) & ~mask) | (data & mask)
                    pending = None
            if en:
                previous = (sel, enable, bool(int(d.pready.value) & sel), cur)

    def extra_errors(self):
        return ['unconsumed AXI %s responses: %r' % (channel, queue)
                for channel, queue in self.response_expected.items() if queue]

    async def transaction(self, wr, addr, count=1, size=2, burst=1, delay=0, err=False):
        await self.cycles(self.rng.randint(0, self.cfg['idle']))
        ident = self.rng.randrange(32)
        prot = self.rng.randrange(8)
        addrs = list(addresses(addr, count, size, burst))
        mapped = addr >> 16 == 0x1000 and ((addr >> 12) & 15) < 8
        data = [self.rng.getrandbits(32) for _ in addrs]
        strobes = [self.rng.randrange(16) & (((1 << (1 << size)) - 1) << (a & 3)) & 15 for a in addrs]
        resp = 3 if not mapped else (2 if err else 0)
        self.cg.sample(burst=burst, direction=int(wr), response=resp, backpressure=delay, size=size, length=count)
        for i, a in enumerate(addrs):
            a &= ~3
            if mapped:
                if err is True or (isinstance(err, set) and i in err):
                    self.errors.add(a)
                else:
                    self.errors.discard(a)
                self.sb.expect('apb', ((a >> 12) & 7, a, int(wr), data[i] if wr else 0, strobes[i] if wr else 0, prot))
                self.cg.sample(slot=(a >> 12) & 7)
                if wr:
                    self.cg.sample(strobe=strobes[i])
        if wr:
            for a, val, strobe in zip(addrs, data, strobes):
                if mapped:
                    a &= ~3
                    mask = sum(0xff << (8*i) for i in range(4) if strobe & (1 << i))
                    self.ref[a] = (self.ref.get(a, 0) & ~mask) | (val & mask)
            self.response_expected['b'].append((ident, resp))
            actual = await self.axi.write(addr, data, strobes, ident, size, burst, prot, delay)
            self.sb.expect('b', (ident, resp))
            self.sb.observe('b', actual)
        else:
            for i, a in enumerate(addrs):
                beat_resp = 3 if not mapped else 2 if (err is True or isinstance(err, set) and i in err) else 0
                self.response_expected['r'].append((ident, self.ref.get(a & ~3, 0) if mapped else 0,
                                                    beat_resp, int(i == count-1)))
            actual = await self.axi.read(addr, count, ident, size, burst, prot, delay)
            for i, a in enumerate(addrs):
                beat_resp = 3 if not mapped else 2 if (err is True or isinstance(err, set) and i in err) else 0
                self.sb.expect('r', (ident, self.ref.get(a & ~3, 0) if mapped else 0, beat_resp, int(i == count-1)))
                self.sb.observe('r', actual[i])


@pyuvm.test()
class bridge_single_rw(BridgeBase):
    async def body(self):
        for slot in range(8):
            addr = 0x10000000 + slot * 4096
            await self.transaction(True, addr)
            await self.transaction(False, addr)


@pyuvm.test()
class bridge_bursts(BridgeBase):
    async def body(self):
        for burst in range(3):
            for size in range(3):
                for wr in (True, False):
                    await self.transaction(wr, 0x10000008, 4, size, burst)
        for wr in (True, False):
            await self.transaction(wr, 0x100007fc, 4)
            await self.transaction(wr, 0x10000ffc, 4, burst=2)
            await self.transaction(wr, 0x10000000, 2, size=0, burst=2)
            for count in (32, 64, 128):
                await self.transaction(wr, 0x10000400, count)
            await self.transaction(wr, 0x10000000)


@pyuvm.test()
class bridge_decerr(BridgeBase):
    async def body(self):
        for addr in (0x10008000, 0x1000ffff, 0x0ffff000, 0x10010000,
                     0x20000000, 0x40000000, 0x80000000, 0x10000000):
            for wr in (True, False):
                await self.transaction(wr, addr, 4)


@pyuvm.test()
class bridge_slverr(BridgeBase):
    async def body(self):
        for wr in (True, False):
            await self.transaction(wr, 0x10000040, 1, err=True)
            await self.transaction(wr, 0x10002000, 4, err=True)
            await self.transaction(wr, 0x10002020, 4, err={1})


@pyuvm.test()
class bridge_waitstates(BridgeBase):
    async def body(self):
        # Abort an APB access held in wait, then verify fresh traffic after reset.
        self.wait_min = self.wait_max = 50
        await self.axi.send('ar', dict(id=7, addr=0x10001000, len=0, size=2, burst=1, prot=0))
        while not (int(self.dut.psel.value) and int(self.dut.penable.value)):
            await FallingEdge(self.clk)
        await FallingEdge(self.clk)
        self.rstn.value = 0
        await self.cycles(3)
        self.rstn.value = 1
        await self.cycles(2)
        self.wait_min = 0
        self.wait_max = 5
        for wr in (True, False):
            # Exercise errors both with and without actual completer wait cycles.
            self.wait_min = self.wait_max = 0
            await self.transaction(wr, 0x10001080, 4, err=True)
            self.wait_min = self.wait_max = 2
            await self.transaction(wr, 0x100010a0, 4, err=True)
            self.wait_min, self.wait_max = 0, 5
            await self.transaction(wr, 0x10001000, 8)
            await self.transaction(wr, 0x10001000, 16)
            await self.transaction(wr, 0x10001000, 256)
            await self.transaction(wr, 0x10001000)


@pyuvm.test()
class bridge_backpressure(BridgeBase):
    async def body(self):
        for wr in (True, False):
            await self.transaction(wr, 0x10000000, 8, delay=5)
        # Competing address channels must both make progress, with their IDs
        # and responses intact; no assumption about the disputed priority rule.
        self.response_expected['b'].append((11, 3))
        self.response_expected['r'].append((19, 0, 3, 1))
        write = cocotb.start_soon(self.axi.write(0x10008000, [0x12345678], [15], 11))
        read = cocotb.start_soon(self.axi.read(0x10009000, 1, 19))
        self.sb.expect('b', (11, 3))
        self.sb.observe('b', await write)
        self.sb.expect('r', (19, 0, 3, 1))
        self.sb.observe('r', (await read)[0])


@pyuvm.test()
class bridge_pclken(BridgeBase):
    async def body(self):
        self.cfg['pclken'] = 'random'
        for wr in (True, False):
            await self.transaction(wr, 0x10003000, 8)


@pyuvm.test()
class bridge_rand(BridgeBase):
    async def body(self):
        self.wait_max = 3
        for _ in range(40 * self.cfg['scale']):
            slot = self.rng.randrange(10)
            addr = 0x10000000 + (slot << 12) + self.rng.randrange(0, 128, 4)
            burst = self.rng.randrange(3)
            count = self.rng.choice((2, 4, 8) if burst == 2 else (1, 2, 4, 8))
            await self.transaction(bool(self.rng.randrange(2)), addr, count,
                                   2, burst, self.rng.randrange(4), bool(self.rng.randrange(5) == 0))

# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""AXI4 manager for a single outstanding transaction, with channel delays."""
from cocotb.triggers import FallingEdge, ReadOnly


class Axi4Manager:
    def __init__(self, dut, clk, rng):
        self.d, self.clk, self.rng = dut, clk, rng
        for n in ('awvalid', 'wvalid', 'arvalid', 'bready', 'rready'):
            self.sig(n).value = 0

    def sig(self, name):
        return getattr(self.d, 's_axi_' + name)

    async def delay(self, n):
        for _ in range(n):
            await FallingEdge(self.clk)

    async def send(self, channel, fields, delay=0):
        await self.delay(delay + 1)
        for key, val in fields.items():
            self.sig(channel + key).value = val
        self.sig(channel + 'valid').value = 1
        while True:
            await ReadOnly()
            ready = int(self.sig(channel + 'ready').value)
            await FallingEdge(self.clk)
            if ready:
                break
        self.sig(channel + 'valid').value = 0

    async def receive(self, channel, fields, delay=0):
        await self.delay(delay + 1)
        self.sig(channel + 'ready').value = 1
        while True:
            await ReadOnly()
            valid = int(self.sig(channel + 'valid').value)
            values = tuple(int(self.sig(channel + f).value) for f in fields) if valid else None
            await FallingEdge(self.clk)
            if valid:
                break
        self.sig(channel + 'ready').value = 0
        return values

    async def write(self, addr, data, strbs, ident=0, size=2, burst=1, prot=0, delay=0):
        await self.send('aw', dict(id=ident, addr=addr, len=len(data)-1, size=size, burst=burst, prot=prot), delay)
        for i, (value, strobe) in enumerate(zip(data, strbs)):
            await self.send('w', dict(data=value, strb=strobe, last=int(i == len(data)-1)), self.rng.randrange(delay+1))
        return await self.receive('b', ('id', 'resp'), delay)

    async def read(self, addr, count, ident=0, size=2, burst=1, prot=0, delay=0):
        await self.send('ar', dict(id=ident, addr=addr, len=count-1, size=size, burst=burst, prot=prot), delay)
        return [await self.receive('r', ('id', 'data', 'resp', 'last'), self.rng.randrange(delay+1)) for _ in range(count)]


class Axi4MemSlave:
    """Single-outstanding AXI4 memory subordinate. Addresses are byte addresses.

    Delay arguments are inclusive maximum cycle counts. Error ranges are
    (start, end_exclusive, response), with response 2=SLVERR or 3=DECERR.
    Outputs are changed at falling edges; handshakes are sampled at rising edges.
    """
    def __init__(self, dut, clk, rng, prefix='sba_', aw_delay=0, w_delay=0,
                 ar_delay=0, b_latency=0, r_latency=0, error_ranges=()):
        self.d, self.clk, self.rng, self.prefix = dut, clk, rng, prefix
        self.delays = dict(aw=aw_delay, w=w_delay, ar=ar_delay, b=b_latency, r=r_latency)
        self.error_ranges = list(error_ranges)
        self.mem, self.transactions = {}, []
        self.width = len(self.sig('wdata')) // 8
        for n in ('awready', 'wready', 'arready', 'bvalid', 'rvalid',
                  'bid', 'bresp', 'rid', 'rdata', 'rresp', 'rlast'):
            self.sig(n).value = 0

    def sig(self, name):
        return getattr(self.d, self.prefix + name)

    def value(self, name):
        return int(self.sig(name).value)

    def delay(self, channel):
        value = self.delays[channel]
        return self.rng.randint(*value) if isinstance(value, tuple) else self.rng.randint(0, value)

    def response(self, addr, size):
        for lo, hi, resp in self.error_ranges:
            if addr < hi and addr + (1 << size) > lo:
                return resp
        return 0

    @staticmethod
    def address(tx, beat):
        addr, step = tx['addr'], 1 << tx['size']
        if tx['burst'] == 0:
            return addr
        if tx['burst'] == 1:
            return (addr & ~(step - 1)) + beat * step if beat else addr
        if tx['burst'] == 2:
            span = (tx['len'] + 1) * step
            base = addr & ~(span - 1)
            return base + ((addr - base + beat * step) % span)
        raise ValueError('reserved AXI burst')

    def header(self, ch):
        tx = {k: self.value(ch + k) for k in ('id', 'addr', 'len', 'size', 'burst')}
        tx.update(channel=ch, data=[], strb=[], resp=[])
        self.transactions.append(tx)
        return tx

    async def run(self):
        from cocotb.triggers import RisingEdge
        aw = ar = None
        wi = ri = 0
        wait = {c: self.delay(c) for c in ('aw', 'w', 'ar')}
        b_due = r_due = None
        while True:
            await RisingEdge(self.clk)
            await ReadOnly()
            fire = {c: self.value(c+'valid') and self.value(c+'ready') for c in ('aw','w','ar','b','r')}
            if fire['aw']:
                aw, wi = self.header('aw'), 0
                wait['aw'] = self.delay('aw')
            if fire['ar']:
                ar, ri = self.header('ar'), 0
                r_due = self.delay('r')
                wait['ar'] = self.delay('ar')
            if fire['w']:
                if aw is None:
                    raise AssertionError('W accepted without AW')
                addr = self.address(aw, wi)
                data, strb, last = (self.value('w' + n) for n in ('data','strb','last'))
                if last != (wi == aw['len']):
                    raise AssertionError('WLAST does not match AWLEN')
                resp = self.response(addr, aw['size'])
                aw['data'].append(data); aw['strb'].append(strb); aw['resp'].append(resp)
                if not resp:
                    base = addr - addr % self.width
                    for lane in range(self.width):
                        if strb & (1 << lane): self.mem[base + lane] = (data >> (8 * lane)) & 255
                wi += 1
                wait['w'] = self.delay('w')
                if wi > aw['len']: b_due = self.delay('b')
            if fire['b']:
                aw, b_due = None, None
            if fire['r']:
                ri += 1
                if ri > ar['len']: ar, r_due = None, None
                else: r_due = self.delay('r')
            await FallingEdge(self.clk)
            for ch, available in (('aw', aw is None), ('w', aw is not None and b_due is None), ('ar', ar is None)):
                self.sig(ch+'ready').value = int(available and wait[ch] == 0)
                if available and wait[ch]: wait[ch] -= 1
            if b_due is not None and not self.value('bvalid'):
                if b_due: b_due -= 1
                else:
                    self.sig('bid').value = aw['id']
                    self.sig('bresp').value = max(aw['resp'])
                    self.sig('bvalid').value = 1
            if fire['b']: self.sig('bvalid').value = 0
            if fire['r']: self.sig('rvalid').value = 0
            if ar is not None and r_due is not None and (not self.value('rvalid') or fire['r']):
                if r_due: r_due -= 1
                else:
                    addr = self.address(ar, ri)
                    resp = self.response(addr, ar['size'])
                    base = addr - addr % self.width
                    data = sum(self.mem.get(base+i, 0) << (8*i) for i in range(self.width))
                    ar['data'].append(data); ar['resp'].append(resp)
                    self.sig('rid').value = ar['id']; self.sig('rdata').value = data
                    self.sig('rresp').value = resp; self.sig('rlast').value = int(ri == ar['len'])
                    self.sig('rvalid').value = 1

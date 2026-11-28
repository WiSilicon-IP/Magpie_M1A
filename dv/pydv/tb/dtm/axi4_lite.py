# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
"""AXI4 and AXI4-Lite memory subordinate for the DTM environment."""
from cocotb.triggers import FallingEdge, ReadOnly


class Axi4MemSlave:
    """Single-outstanding AXI4 memory subordinate. Addresses are byte addresses.

    Delay arguments are inclusive maximum cycle counts. Error ranges are
    (start, end_exclusive, response), with response 2=SLVERR or 3=DECERR.
    Outputs are changed at falling edges; handshakes are sampled at rising edges.
    """
    def __init__(self, dut, clk, rng, prefix='sba_', aw_delay=0, w_delay=0,
                 ar_delay=0, b_latency=0, r_latency=0, error_ranges=(), read_size_hint=None):
        self.d, self.clk, self.rng, self.prefix = dut, clk, rng, prefix
        self.delays = dict(aw=aw_delay, w=w_delay, ar=ar_delay, b=b_latency, r=r_latency)
        self.error_ranges = list(error_ranges)
        self.read_size_hint = read_size_hint
        self.mem, self.transactions = {}, []
        self.width = len(self.sig('wdata')) // 8
        for n in ('awready', 'wready', 'arready', 'bvalid', 'rvalid',
                  'bid', 'bresp', 'rid', 'rdata', 'rresp', 'rlast'):
            if self.has(n): self.sig(n).value = 0

    def sig(self, name):
        return getattr(self.d, self.prefix + name)

    def has(self, name):
        return hasattr(self.d, self.prefix + name)

    def optional_value(self, name, default):
        return self.value(name) if self.has(name) else default

    def optional_drive(self, name, value):
        if self.has(name): self.sig(name).value = value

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
        size = self.read_size_hint if ch == 'ar' else None
        if callable(size): size = size()
        if size is None: size = (self.width.bit_length() - 1)
        tx = {'id': self.optional_value(ch + 'id', 0), 'addr': self.value(ch + 'addr'),
              'len': self.optional_value(ch + 'len', 0),
              'size': self.optional_value(ch + 'size', size),
              'burst': self.optional_value(ch + 'burst', 1)}
        tx.update(channel=ch, data=[], strb=[], resp=[])
        self.transactions.append(tx)
        return tx

    async def run(self):
        from cocotb.triggers import RisingEdge
        aw = ar = None
        wi = ri = 0
        wait = {c: self.delay(c) for c in ('aw', 'w', 'ar')}
        b_due = r_due = None
        await FallingEdge(self.clk)
        while True:
            await ReadOnly()
            fire = {c: self.value(c+'valid') and self.value(c+'ready') for c in ('aw','w','ar','b','r')}
            aw_header = self.header('aw') if fire['aw'] else None
            ar_header = self.header('ar') if fire['ar'] else None
            write_values = ((self.value('wdata'), self.value('wstrb'), self.optional_value('wlast', 1))
                            if fire['w'] else None)
            await RisingEdge(self.clk)
            if fire['aw']:
                aw, wi = aw_header, 0
                wait['aw'] = self.delay('aw')
            if fire['ar']:
                ar, ri = ar_header, 0
                r_due = self.delay('r')
                wait['ar'] = self.delay('ar')
            if fire['w']:
                if aw is None:
                    raise AssertionError('W accepted without AW')
                addr = self.address(aw, wi)
                data, strb, last = write_values
                if last != (wi == aw['len']):
                    raise AssertionError('WLAST does not match AWLEN')
                if not self.has('awsize') and strb:
                    first = (strb & -strb).bit_length() - 1
                    end = strb.bit_length()
                    resp = max((self.response(addr - addr % self.width + lane, 0)
                                for lane in range(first, end) if strb & (1 << lane)), default=0)
                    aw['size'] = (end - first - 1).bit_length()
                else:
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
                    self.optional_drive('bid', aw['id'])
                    self.sig('bresp').value = max(aw['resp'])
                    self.sig('bvalid').value = 1
            if fire['b']: self.sig('bvalid').value = 0
            if fire['r']: self.sig('rvalid').value = 0
            if ar is not None and r_due is not None and (not self.value('rvalid') or fire['r']):
                if r_due: r_due -= 1
                else:
                    addr = self.address(ar, ri)
                    base = addr - addr % self.width
                    # AXI4-Lite carries no read size or byte enables. Its
                    # response describes the whole bus word, even when the
                    # manager will subsequently select a narrower value.
                    response_addr = addr if self.has('arsize') else base
                    response_size = ar['size'] if self.has('arsize') else self.width.bit_length() - 1
                    resp = self.response(response_addr, response_size)
                    data = sum(self.mem.get(base+i, 0) << (8*i) for i in range(self.width))
                    ar['data'].append(data); ar['resp'].append(resp)
                    self.optional_drive('rid', ar['id']); self.sig('rdata').value = data
                    self.sig('rresp').value = resp; self.optional_drive('rlast', int(ri == ar['len']))
                    self.sig('rvalid').value = 1

# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Pin-level JTAG host and independent TAP observer (LSB first)."""
import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer, ReadOnly

TRANS = {
    'TLR': ('RTI', 'TLR'), 'RTI': ('RTI', 'SEL_DR'),
    'SEL_DR': ('CAP_DR', 'SEL_IR'), 'CAP_DR': ('SHF_DR', 'EX1_DR'),
    'SHF_DR': ('SHF_DR', 'EX1_DR'), 'EX1_DR': ('PAU_DR', 'UPD_DR'),
    'PAU_DR': ('PAU_DR', 'EX2_DR'), 'EX2_DR': ('SHF_DR', 'UPD_DR'),
    'UPD_DR': ('RTI', 'SEL_DR'), 'SEL_IR': ('CAP_IR', 'TLR'),
    'CAP_IR': ('SHF_IR', 'EX1_IR'), 'SHF_IR': ('SHF_IR', 'EX1_IR'),
    'EX1_IR': ('PAU_IR', 'UPD_IR'), 'PAU_IR': ('PAU_IR', 'EX2_IR'),
    'EX2_IR': ('SHF_IR', 'UPD_IR'), 'UPD_IR': ('RTI', 'SEL_DR')}


class JtagBfm:
    def __init__(self, dut, period_ns, rng, phase_ns=0, jitter=0, duty=0.5):
        if period_ns <= 0 or phase_ns < 0 or not 0 < duty < 1 or not 0 <= jitter < 1:
            raise ValueError('invalid TCK timing')
        self.dut, self.period, self.rng = dut, period_ns, rng
        self.phase, self.jitter, self.duty = phase_ns, jitter, duty
        self.retries = self.reads = self.writes = 0
        self.idle_cycles = 0
        self.scan_callback = None

    def start(self):
        self.dut.tck.value = 0
        self.dut.tms.value = 1
        self.dut.tdi.value = 0
        self.task = cocotb.start_soon(self._clock())

    async def _clock(self):
        if self.phase:
            await Timer(round(self.phase * 1000), unit='ps')
        while True:
            delay = self.period * (1-self.duty) * (1+self.rng.uniform(-self.jitter, self.jitter))
            await Timer(max(1, round(delay * 1000)), unit='ps')
            self.dut.tck.value = 1
            delay = self.period * self.duty * (1+self.rng.uniform(-self.jitter, self.jitter))
            await Timer(max(1, round(delay * 1000)), unit='ps')
            self.dut.tck.value = 0

    async def cycle(self, tms, tdi=0):
        await FallingEdge(self.dut.tck)
        self.dut.tms.value, self.dut.tdi.value = tms, tdi
        await RisingEdge(self.dut.tck)
        await ReadOnly()
        return int(self.dut.tdo.value)

    async def reset(self):
        for _ in range(5):
            await self.cycle(1)
        await self.cycle(0)

    async def idle(self, n):
        for _ in range(n):
            await self.cycle(0)

    async def _scan(self, value, n, ir):
        if n < 1:
            raise ValueError('scan length must be positive')
        for tms in ([1, 1, 0, 0] if ir else [1, 0, 0]):
            await self.cycle(tms)
        out = 0
        for i in range(n):
            out |= (await self.cycle(int(i == n-1), (value >> i) & 1)) << i
        await self.cycle(1)
        await self.cycle(0)
        if self.scan_callback:
            self.scan_callback('IR' if ir else 'DR', value, n, out)
        return out

    async def ir_scan(self, value, n=5):
        return await self._scan(value, n, True)

    async def dr_scan(self, bits, n):
        return await self._scan(bits, n, False)

    async def read_idcode(self):
        await self.ir_scan(1)
        return await self.dr_scan(0, 32)

    async def read_dtmcs(self):
        await self.ir_scan(0x10)
        return await self.dr_scan(0, 32)

    async def dmireset(self):
        await self.ir_scan(0x10)
        await self.dr_scan(1 << 16, 32)

    async def _dmi(self, addr, data, op, idle=None):
        if not 0 <= addr < 128 or not 0 <= data < (1 << 32):
            raise ValueError('DMI address or data out of range')
        if idle is not None and idle < 0:
            raise ValueError('DMI idle cycles must be non-negative')
        delay = self.idle_cycles if idle is None else idle
        for _ in range(8):
            await self.ir_scan(0x11)
            await self.dr_scan((addr << 34) | (data << 2) | op, 41)
            if op == 1: self.reads += 1
            else: self.writes += 1
            await self.idle(delay)
            response = await self.dr_scan(0, 41)
            status = response & 3
            if status == 0:
                return (response >> 2) & 0xffffffff
            if status != 3:
                raise RuntimeError('DMI failure status %d' % status)
            self.retries += 1
            await self.dmireset()
            delay = max(1, delay * 2)
        raise RuntimeError('DMI remained busy after retries')

    async def dmi_read(self, addr, idle=None):
        return await self._dmi(addr, 0, 1, idle)

    async def dmi_write(self, addr, data, idle=None):
        return await self._dmi(addr, data, 2, idle)

    async def tap_walk(self):
        # Visit pause and exit2 for both scan chains, returning to RTI.
        for path in ([1, 0, 0, 1, 0, 1, 0, 1, 1, 0],
                     [1, 1, 0, 0, 1, 0, 1, 0, 1, 1, 0]):
            for bit in path:
                await self.cycle(bit)


class JtagMonitor:
    def __init__(self, dut, callback=None):
        self.dut, self.callback = dut, callback
        self.state, self.ir = 'TLR', 1
        self.path, self.transactions, self.transitions = [], [], []
        self.bits_in = self.bits_out = self.n = 0

    def start(self):
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await RisingEdge(self.dut.tck)
            await ReadOnly()
            state = self.state
            tms = int(self.dut.tms.value)
            tdi = int(self.dut.tdi.value)
            tdo = int(self.dut.tdo.value)
            if state in ('CAP_DR', 'CAP_IR'):
                self.bits_in = self.bits_out = self.n = 0
                self.path = []
            self.path.append(state)
            if state in ('SHF_IR', 'SHF_DR'):
                self.bits_in |= tdi << self.n
                self.bits_out |= tdo << self.n
                self.n += 1
            if state in ('UPD_IR', 'UPD_DR'):
                txn = dict(kind=state[-2:], ir=self.ir, bits_in=self.bits_in,
                           bits_out=self.bits_out, n=self.n, path=tuple(self.path))
                if state == 'UPD_IR':
                    self.ir = self.bits_in
                self.transactions.append(txn)
                if self.callback: self.callback(txn)
            self.state = TRANS[state][tms]
            if self.state == 'TLR': self.ir = 1
            self.transitions.append((state, tms, self.state))

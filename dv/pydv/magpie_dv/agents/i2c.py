# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Open-drain I2C bus helpers. All drive changes occur on falling PCLK."""
from cocotb.triggers import FallingEdge


class I2cMasterBfm:
    def __init__(self, dut, clk, period=80, second=False):
        self.dut, self.clk, self.period = dut, clk, period
        prefix = 'bfm2' if second else 'bfm'
        self.scl_low = getattr(dut, prefix + '_scl_low')
        self.sda_low = getattr(dut, prefix + '_sda_low')
        self.won_at = None
        self.position = None

    async def delay(self, n=None):
        for _ in range(n if n is not None else self.period // 2):
            await FallingEdge(self.clk)

    async def high(self):
        self.scl_low.value = 0
        for _ in range(10000):
            await FallingEdge(self.clk)
            if int(self.dut.scl.value):
                await self.delay()
                return
        raise TimeoutError('SCL remained low')

    async def start(self):
        self.sda_low.value = 0
        await self.high()
        self.sda_low.value = 1
        await self.delay()
        self.scl_low.value = 1
        await self.delay()

    async def stop(self):
        self.scl_low.value = 1
        self.sda_low.value = 1
        await self.delay()
        await self.high()
        self.sda_low.value = 0
        await self.delay()

    async def write_byte(self, data):
        for bit in range(7, -1, -1):
            self.sda_low.value = not ((data >> bit) & 1)
            await self.delay()
            await self.high()
            self.scl_low.value = 1
        self.sda_low.value = 0
        await self.delay()
        await self.high()
        ack = not int(self.dut.sda.value)
        self.scl_low.value = 1
        await self.delay()
        return ack

    async def read_byte(self, ack=True):
        data = 0
        self.sda_low.value = 0
        for _ in range(8):
            await self.delay()
            await self.high()
            data = (data << 1) | int(self.dut.sda.value)
            self.scl_low.value = 1
        self.sda_low.value = bool(ack)
        await self.delay()
        await self.high()
        self.scl_low.value = 1
        await self.delay()
        self.sda_low.value = 0
        return data

    async def compete(self, address, data):
        """Join the DUT START and arbitrate each transmitted bit on the wire.

        Follow the DUT clock until losing; after winning, generate the rest of
        the clock and STOP. Return (byte index, bit index) of the first loss.
        """
        assert self.scl_low is self.dut.bfm2_scl_low
        prev_scl = prev_sda = 1
        for _ in range(3000):
            await FallingEdge(self.clk)
            scl, sda = int(self.dut.scl.value), int(self.dut.sda.value)
            if prev_sda and not sda and scl and prev_scl:
                self.sda_low.value = 1  # join the same START
                break
            prev_scl, prev_sda = scl, sda
        else:
            raise TimeoutError('competing master did not see START')

        # Wait for the DUT to pull SCL low, then set up each bit on low.
        while int(self.dut.scl.value):
            await FallingEdge(self.clk)
        won = False
        loss = None
        for byte_index, value in enumerate((address, data)):
            for bit in range(8):
                self.position = (byte_index, bit)
                send = (value >> (7 - bit)) & 1
                self.sda_low.value = not send
                if not won:
                    # Participate in wired-AND clock synchronization: hold
                    # the low phase briefly, then release for the DUT clock.
                    self.scl_low.value = 1
                    await self.delay(4)
                    self.scl_low.value = 0
                if won:
                    await self.delay(16)
                    await self.high()
                else:
                    for _ in range(3000):
                        await FallingEdge(self.clk)
                        if int(self.dut.scl.value):
                            break
                    else:
                        raise TimeoutError('competing master waiting for SCL high')
                    if send and not int(self.dut.sda.value):
                        loss = (byte_index, bit)
                        self.sda_low.value = 0
                        self.scl_low.value = 0
                        return loss
                    # The DUT samples late in SCL high. Its OE releases when it loses.
                    await self.delay(15)
                    if not send and not int(self.dut.scl_oe.value) and not int(self.dut.sda_oe.value):
                        self.won_at = (byte_index, bit)
                        won = True
                if won:
                    self.scl_low.value = 1
                    await self.delay(16)
                else:
                    while int(self.dut.scl.value):
                        await FallingEdge(self.clk)
            self.sda_low.value = 0
            if won:
                await self.delay(16)
                await self.high()
                self.scl_low.value = 1
                await self.delay(16)
            else:
                while not int(self.dut.scl.value):
                    await FallingEdge(self.clk)
                while int(self.dut.scl.value):
                    await FallingEdge(self.clk)
        if won:
            await self.stop()
        return loss


class I2cMonitor:
    """Collect wire-level starts, stops, bytes, ACKs and rising-edge periods."""
    def __init__(self, dut, clk, sb, master_div=None):
        self.dut, self.clk, self.sb = dut, clk, sb
        self.master_div = master_div
        self.events, self.periods, self.widths = [], [], []
        self.timing_events = []

    async def run(self):
        pscl = psda = 1
        count = bits = byte = 0
        last_rise = last_fall = None
        previous_rise = False
        active = False
        while True:
            await FallingEdge(self.clk)
            count += 1
            scl, sda = int(self.dut.scl.value), int(self.dut.sda.value)
            if active and previous_rise and scl and sda != psda:
                self.sb._err('SDA changed immediately after SCL rising edge (hold violation)')
            # Data must already be stable when SCL rises. START/STOP are
            # detected separately, while SCL remains high.
            if active and not pscl and scl and sda != psda:
                self.sb._err('SDA changed at SCL rising edge (setup violation)')
            if psda and not sda and scl and pscl:
                self.events.append(('start',))
                self.timing_events.append(('start', count, last_rise))
                active, bits, byte = True, 0, 0
            elif not psda and sda and scl and pscl:
                self.events.append(('stop',))
                self.timing_events.append(('stop', count, last_rise))
                active = False
            elif pscl and not scl:
                if active and last_rise is not None and 1 <= bits <= 8:
                    self.widths.append(('high', count - last_rise, bits))
                last_fall = count
            elif not pscl and scl:
                if active and last_fall is not None and 1 <= bits <= 7:
                    self.widths.append(('low', count - last_fall, bits))
                if last_rise is not None and active:
                    period = count - last_rise
                    self.periods.append(period)
                    timing = self.master_div() if self.master_div else None
                    if timing is not None:
                        div, low, high = timing if isinstance(timing, tuple) else (timing, 0, 0)
                        minimum = 4 * (div + 1) + low + high
                        if 1 <= bits <= 8 and period < minimum:
                            self.sb._err("SCL period %d below timing minimum %d" %
                                         (period, minimum))
                last_rise = count
                if active:
                    if bits < 8:
                        byte = (byte << 1) | sda
                        bits += 1
                    else:
                        self.events.append(('byte', byte, not bool(sda)))
                        bits, byte = 0, 0
            previous_rise = bool(not pscl and scl)
            pscl, psda = scl, sda


class I2cSlaveBfm:
    """Behavioral 7-bit slave, with configurable byte ACK and read data."""
    def __init__(self, dut, clk, address, ack=None, read_data=(), stretch=0):
        self.dut, self.clk, self.address = dut, clk, address
        self.ack = ack or (lambda index, byte: True)
        self.read_data = list(read_data)
        self.stretch = stretch
        self.received = []

    async def run(self):
        prev_scl = prev_sda = 1
        state, bits, byte, index = 'idle', 0, 0, 0
        selected = reading = False
        tx = 0xff
        stretch_left = 0
        while True:
            await FallingEdge(self.clk)
            if stretch_left:
                stretch_left -= 1
                if not stretch_left:
                    self.dut.bfm_scl_low.value = 0
            scl, sda = int(self.dut.scl.value), int(self.dut.sda.value)
            start = prev_sda and not sda and scl and prev_scl
            stop = not prev_sda and sda and scl and prev_scl
            rise, fall = not prev_scl and scl, prev_scl and not scl
            if start:
                state, bits, byte, index = 'address', 0, 0, 0
                self.dut.bfm_sda_low.value = 0
            elif stop:
                state = 'idle'
                self.dut.bfm_sda_low.value = 0
            elif state in ('address', 'write') and rise:
                byte = (byte << 1) | sda
                bits += 1
                if bits == 8:
                    if state == 'address':
                        selected, reading = (byte >> 1) == self.address, bool(byte & 1)
                    else:
                        self.received.append(byte)
                    answer = selected and self.ack(index, byte)
                    index += 1
                    state = 'ack_setup'
            elif state == 'ack_setup' and fall:
                if self.stretch:
                    self.dut.bfm_scl_low.value = 1
                    stretch_left = self.stretch
                self.dut.bfm_sda_low.value = answer
                state = 'ack_high'
            elif state == 'ack_high' and fall:
                self.dut.bfm_sda_low.value = 0
                bits, byte = 0, 0
                if not answer:
                    state = 'idle'
                elif reading:
                    tx = self.read_data.pop(0) if self.read_data else 0xff
                    self.dut.bfm_sda_low.value = not bool(tx & 0x80)
                    state = 'read'
                else:
                    state = 'write'
            elif state == 'read' and rise:
                bits += 1
            elif state == 'read' and fall:
                if bits == 8:
                    self.dut.bfm_sda_low.value = 0
                    state = 'read_ack'
                else:
                    self.dut.bfm_sda_low.value = not bool(tx & (0x80 >> bits))
            elif state == 'read_ack' and rise:
                answer = not sda
            elif state == 'read_ack' and fall:
                if answer:
                    tx = self.read_data.pop(0) if self.read_data else 0xff
                    bits = 0
                    self.dut.bfm_sda_low.value = not bool(tx & 0x80)
                    state = 'read'
                else:
                    state = 'idle'
            prev_scl, prev_sda = scl, sda

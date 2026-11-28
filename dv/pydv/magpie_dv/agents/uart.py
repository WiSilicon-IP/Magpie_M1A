# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Clock-based UART stimulus and monitor, independent of the APB interface."""
from dataclasses import dataclass
from math import gcd
from cocotb.triggers import FallingEdge


@dataclass(frozen=True)
class UartFormat:
    div: int = 1
    bits: int = 8
    parity: str = 'none'
    stops: int = 1

    @property
    def period(self):
        return 16 * (self.div + 1)


@dataclass(frozen=True)
class UartFrame:
    data: int
    parity_error: bool = False
    framing_error: bool = False
    stops: tuple = (1,)
    bit_period: float = 0


class UartTx:
    """Drive uart_rx_i on falling PCLK edges; skew is a fractional bit period."""
    def __init__(self, pin, clk, fmt=None, start_callback=None, receive_callback=None,
                 glitch_callback=None):
        self.pin, self.clk = pin, clk
        self.fmt = fmt or UartFormat()
        self._fraction = 0.0
        self.start_callback = start_callback
        self.receive_callback = receive_callback
        self.glitch_callback = glitch_callback

    async def _hold(self, value, clocks):
        self.pin.value = value
        for _ in range(clocks):
            await FallingEdge(self.clk)

    async def send(self, data, parity_error=False, framing_error=False, skew=0.0,
                   second_stop_error=False):
        fmt = self.fmt
        if fmt.parity not in ('none', 'even', 'odd') or not 5 <= fmt.bits <= 8:
            raise ValueError('invalid UART format')
        await FallingEdge(self.clk)
        bits = [0] + [(data >> i) & 1 for i in range(fmt.bits)]
        if fmt.parity != 'none':
            p = (data & ((1 << fmt.bits) - 1)).bit_count() % 2
            bits.append(p ^ (fmt.parity == 'odd') ^ parity_error)
        bits += [0 if framing_error else 1] + [0 if second_stop_error else 1] * (fmt.stops - 1)
        if self.start_callback:
            self.start_callback()
        stop_index = 1 + fmt.bits + (fmt.parity != 'none')
        for index, bit in enumerate(bits):
            duration = fmt.period * (1 + skew) + self._fraction
            clocks = int(duration)
            self._fraction = duration - clocks
            if index == stop_index and self.receive_callback:
                half = clocks // 2
                await self._hold(int(bit), half)
                self.receive_callback(data & ((1 << fmt.bits) - 1),
                                      bool(parity_error and fmt.parity != 'none'),
                                      bool(framing_error))
                await self._hold(int(bit), clocks - half)
            else:
                await self._hold(int(bit), clocks)
        self.pin.value = 1
        await self._hold(1, fmt.period)

    async def glitch(self, clocks=None):
        await FallingEdge(self.clk)
        if self.glitch_callback:
            self.glitch_callback()
        await self._hold(0, clocks or max(1, self.fmt.period // 4))
        await self._hold(1, self.fmt.period)

    async def send_break(self, bit_times=13):
        await FallingEdge(self.clk)
        if self.start_callback:
            self.start_callback()
        stop_middle = self.fmt.period * (1 + self.fmt.bits + (self.fmt.parity != 'none')) + self.fmt.period // 2
        await self._hold(0, stop_middle)
        if self.receive_callback:
            self.receive_callback(0, self.fmt.parity == 'odd', True)
        await self._hold(0, self.fmt.period * bit_times - stop_middle)
        await self._hold(1, self.fmt.period * 2)


class UartRx:
    """Decode TX line and publish UartFrame objects via callback."""
    def __init__(self, pin, clk, callback, fmt=None, error_callback=None, start_callback=None):
        self.pin, self.clk, self.callback = pin, clk, callback
        self.fmt = fmt or UartFormat()
        self._cycle = 0
        self._edge_at = None
        self._last_level = 1
        self._intervals = []
        self.error_callback = error_callback
        self.start_callback = start_callback
        self._in_frame = False

    async def _wait(self, clocks):
        for _ in range(clocks):
            await FallingEdge(self.clk)
            self._cycle += 1
            level = int(self.pin.value)
            if level != self._last_level:
                if self._edge_at is not None:
                    interval = self._cycle - self._edge_at
                    self._intervals.append(interval)
                    if self._in_frame and interval % self.fmt.period and self.error_callback:
                        self.error_callback('TX transition after %d clocks, expected a multiple of %d' %
                                            (interval, self.fmt.period))
                self._edge_at = self._cycle
                self._last_level = level

    async def run(self):
        last = 1
        while True:
            await self._wait(1)
            v = int(self.pin.value)
            if last and not v:
                if self.start_callback:
                    self.start_callback()
                self._intervals = []
                self._edge_at = self._cycle
                fmt = self.fmt
                self._in_frame = True
                await self._wait(fmt.period // 2)
                if int(self.pin.value):
                    if self.error_callback:
                        self.error_callback('TX start bit shorter than half a bit')
                    self._in_frame = False
                    last = 1
                    continue
                data = 0
                for i in range(fmt.bits):
                    await self._wait(fmt.period)
                    data |= int(self.pin.value) << i
                perr = False
                if fmt.parity != 'none':
                    await self._wait(fmt.period)
                    parity = int(self.pin.value)
                    perr = bool(parity ^ (data.bit_count() % 2) ^ (fmt.parity == 'odd'))
                stops = []
                for _ in range(fmt.stops):
                    await self._wait(fmt.period)
                    stops.append(int(self.pin.value))
                period = 0
                for interval in self._intervals:
                    period = gcd(period, interval)
                self._in_frame = False
                self.callback(UartFrame(data, perr, not all(stops), tuple(stops), period))
                last = int(self.pin.value)
            else:
                last = v

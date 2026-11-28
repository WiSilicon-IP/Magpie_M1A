# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""SPI pin-level peers. All pin drives occur on PCLK falling edges."""
from collections import deque
from cocotb.triggers import FallingEdge


def bit(word, index, width, lsb):
    return (word >> (index if lsb else width - index - 1)) & 1


class SpiSlaveBfm:
    def __init__(self, dut, clk, scoreboard=None):
        self.dut, self.clk, self.scoreboard = dut, clk, scoreboard
        self.expected = deque()
        self.expected_word = None
        self.tx = deque()
        self.rx = []
        self.cpol = self.cpha = self.lsb = 0
        self.width, self.cs = 8, 0
        self.edges = []
        self.cs_history = []
        self.div = None

    def configure(self, cpol=0, cpha=0, lsb=0, width=8, cs=0, div=None):
        self.cpol, self.cpha, self.lsb, self.width, self.cs = cpol, cpha, lsb, width, cs
        self.div = div

    async def run(self):
        selected = False
        prev = self.cpol
        index = rx = word = 0
        cycle = 0
        last_edge = None
        edge_in_frame = 0
        last_mosi = 0
        cs_start = None
        frame_edges = 0
        while True:
            await FallingEdge(self.clk)
            cycle += 1
            active = bool(int(self.dut.cs_n_oe.value)) and not (int(self.dut.cs_n_o.value) & (1 << self.cs))
            if int(self.dut.cs_n_oe.value):
                self.cs_history.append(int(self.dut.cs_n_o.value))
            sck = int(self.dut.sck_o.value)
            if active and not selected:
                word = self.tx.popleft() if self.tx else 0
                index = rx = 0
                last_edge = None
                edge_in_frame = 0
                self.expected_word = None
                cs_start = cycle
                frame_edges = 0
                prev = self.cpol
                if not self.cpha:
                    self.dut.miso_i.value = bit(word, 0, self.width, self.lsb)
            if active and sck != prev:
                self.edges.append(cycle)
                leading = sck != self.cpol
                if self.scoreboard and self.div is not None and frame_edges == 0 and cycle - cs_start < self.div + 1:
                    self.scoreboard._err("SPI CS setup shorter than one SCK half-period")
                frame_edges += 1
                if self.scoreboard and self.div is not None and last_edge is not None and edge_in_frame:
                    if cycle - last_edge != self.div + 1:
                        self.scoreboard._err("SPI SCK half-period got %d expected %d" %
                                             (cycle - last_edge, self.div + 1))
                last_edge = cycle
                edge_in_frame = (edge_in_frame + 1) % (2 * self.width)
                if leading != bool(self.cpha):
                    observed = int(self.dut.mosi_o.value)
                    if self.scoreboard and observed != last_mosi:
                        self.scoreboard._err("SPI MOSI changed on sampling edge")
                    if self.expected_word is None and self.expected:
                        self.expected_word = self.expected.popleft()
                    if self.expected_word is not None and self.scoreboard:
                        expected = bit(self.expected_word, index, self.width, self.lsb)
                        if observed != expected:
                            self.scoreboard._err("SPI MOSI bit %d got %d expected %d" %
                                                 (index, observed, expected))
                    rx |= observed << (index if self.lsb else self.width - 1 - index)
                    index += 1
                    if index == self.width:
                        self.rx.append(rx)
                        self.expected_word = None
                        index = rx = 0
                        word = self.tx.popleft() if self.tx else 0
                else:
                    self.dut.miso_i.value = bit(word, index, self.width, self.lsb)
            if selected and not active and int(self.dut.cs_n_oe.value) and self.div is not None:
                if frame_edges and frame_edges % (2 * self.width) == 0 and cycle - last_edge < self.div + 1:
                    if self.scoreboard:
                        self.scoreboard._err("SPI CS hold shorter than one SCK half-period")
            prev, selected = sck, active
            last_mosi = int(self.dut.mosi_o.value)


class SpiMasterBfm:
    def __init__(self, dut, clk, scoreboard=None):
        self.dut, self.clk = dut, clk
        self.scoreboard = scoreboard

    async def _wait(self, n, expected_miso=None):
        for cycle in range(n):
            await FallingEdge(self.clk)
            # The slave synchronizes SCK before updating MISO. Check the last
            # two PCLK samples of the setup window, after that latency.
            if expected_miso is not None and cycle >= n - 2:
                actual = int(self.dut.miso_o.value)
                if self.scoreboard and actual != expected_miso:
                    self.scoreboard._err("slave MISO setup got %d expected %d" %
                                         (actual, expected_miso))

    async def transfer(self, words, width=8, cpol=0, cpha=0, lsb=0, half_period=8, cs_setup=8, cs_hold=8, expected=None):
        if half_period < 4:
            raise ValueError("slave SCK half-period must be at least four PCLK cycles")
        await FallingEdge(self.clk)
        self.dut.sck_i.value = cpol
        self.dut.cs_n_i.value = 1
        await self._wait(cs_setup)
        self.dut.cs_n_i.value = 0
        await self._wait(cs_setup)
        if self.scoreboard and int(self.dut.miso_oe.value) != 1:
            self.scoreboard._err("slave MISO output enable was not asserted while selected")
        received = []
        for frame, word in enumerate(words):
            rx = 0
            if not cpha:
                self.dut.mosi_i.value = bit(word, 0, width, lsb)
            first = bit(expected[frame], 0, width, lsb) if expected is not None and not cpha else None
            await self._wait(half_period, first)
            for i in range(width):
                if cpha:
                    self.dut.mosi_i.value = bit(word, i, width, lsb)
                self.dut.sck_i.value = 1 - cpol
                if not cpha:
                    rx |= int(self.dut.miso_o.value) << (i if lsb else width - i - 1)
                sampled = bit(expected[frame], i, width, lsb) if expected is not None and cpha else None
                await self._wait(half_period, sampled)
                self.dut.sck_i.value = cpol
                if cpha:
                    rx |= int(self.dut.miso_o.value) << (i if lsb else width - i - 1)
                elif i + 1 < width:
                    self.dut.mosi_i.value = bit(word, i + 1, width, lsb)
                next_bit = bit(expected[frame], i + 1, width, lsb) if expected is not None and not cpha and i + 1 < width else None
                await self._wait(half_period, next_bit)
            received.append(rx)
        await self._wait(cs_hold)
        self.dut.cs_n_i.value = 1
        await self._wait(cs_hold)
        if self.scoreboard and int(self.dut.miso_oe.value) != 0:
            self.scoreboard._err("slave MISO output enable remained asserted after deselect")
        return received

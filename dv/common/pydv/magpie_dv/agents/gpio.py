# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""GPIO pin agent: drives gpio_i on falling edges, keeps a per-cycle history."""
import cocotb
from cocotb.triggers import FallingEdge


class GpioPins:
    def __init__(self, dut, clk, i="gpio_i", o="gpio_o", oe="gpio_oe", width=32):
        self.clk = clk
        self.pin_i = getattr(dut, i)
        self.pin_o = getattr(dut, o)
        self.pin_oe = getattr(dut, oe)
        self.width = width
        self.value = 0
        self.pin_i.value = 0

    def drive(self, v):
        """Set gpio_i now (call at a falling edge)."""
        self.value = v & ((1 << self.width) - 1)
        self.pin_i.value = self.value

    async def random_activity(self, rng, cycles, toggle_prob=0.05, hold=(1, 20)):
        """Random per-pin toggling; returns when done."""
        n = 0
        while n < cycles:
            h = rng.randint(*hold)
            mask = 0
            for b in range(self.width):
                if rng.random() < toggle_prob:
                    mask |= 1 << b
            await FallingEdge(self.clk)
            self.drive(self.value ^ mask)
            for _ in range(h - 1):
                await FallingEdge(self.clk)
            n += h

    def outputs(self):
        return int(self.pin_o.value), int(self.pin_oe.value)

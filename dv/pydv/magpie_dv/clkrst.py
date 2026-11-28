# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Clock and reset helpers.

Timing convention used by every agent in this library: the testbench DRIVES
and SAMPLES on the FALLING edge of the clock.  The DUT is purely posedge, so
falling-edge driving gives half a cycle of setup/hold and avoids the
"value read right after RisingEdge" race that differs between Icarus,
Verilator and VCS.
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer


def start_clock(clk, period_ns=10):
    """Start a free-running clock (default 100 MHz)."""
    c = Clock(clk, period_ns, unit="ns")
    cocotb.start_soon(c.start())
    return c


async def reset_dut(clk, rstn, cycles=5, active_low=True):
    """Assert reset for `cycles` clocks, release on a falling edge."""
    rstn.value = 0 if active_low else 1
    for _ in range(cycles):
        await RisingEdge(clk)
    await FallingEdge(clk)
    rstn.value = 1 if active_low else 0
    await FallingEdge(clk)


class ClkRst:
    """Convenience bundle: clock + async active-low reset."""

    def __init__(self, clk, rstn, period_ns=10):
        self.clk = clk
        self.rstn = rstn
        self.period_ns = period_ns

    def start(self):
        return start_clock(self.clk, self.period_ns)

    async def reset(self, cycles=5):
        await reset_dut(self.clk, self.rstn, cycles)

    async def cycles(self, n):
        for _ in range(n):
            await FallingEdge(self.clk)

    async def ns(self, t):
        await Timer(t, unit="ns")

# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import random
import cocotb
from cocotb.clock import Clock
from magpie_dv.scoreboard import Scoreboard
from magpie_dv.agents.axi4 import Axi4Manager
from axi4_lite import Axi4MemSlave
from sba_model import SbaReference, SBCS, SBADDRESS0, SBDATA0, AUTOINCREMENT, ERROR


@cocotb.test()
async def axi_mem_loop(dut):
    sb = Scoreboard('loop', dut._log)
    def check(name, actual, expected):
        sb.expect(name, expected)
        sb.observe(name, actual)
    model = SbaReference((1 << 29) | (32 << 5) | 7)
    model.access(SBCS, True, (2 << 17) | AUTOINCREMENT)
    model.access(SBADDRESS0, True, 0x100)
    _, request = model.access(SBDATA0, True, 0x12345678)
    check('request', request, {'write': True, 'address': 0x100, 'size': 2, 'data': 0x12345678})
    model.complete()
    check('increment', model.address, 0x104)
    model.access(SBCS, True, 7 << 17)
    model.access(SBDATA0, True, 0)
    check('unsupported', model.error, 4)
    model.access(SBCS, True, ERROR | (2 << 17))
    check('clear', model.error, 0)
    model.access(SBCS, True, (2 << 17) | AUTOINCREMENT | (1 << 20) | (1 << 15))
    _, request = model.access(SBADDRESS0, True, 0x180)
    check('read-on-address', (request['write'], request['address']), (False, 0x180))
    model.access(SBDATA0, True, 0xdeadbeef)
    check('busy access', (model.busyerror, model.data), (True, 0))
    model.complete(data=0xabcdef01)
    check('read completion', (model.data, model.address), (0xabcdef01, 0x184))
    model.access(SBADDRESS0, True, 0x200)
    check('address writable while sticky', (model.address, model.pending), (0x200, None))
    model.access(SBCS, True, (1 << 22) | (2 << 17) | (1 << 15))
    result, request = model.access(SBDATA0, False)
    check('read-on-data returns old value', (result, request['address']), (0xabcdef01, 0x200))
    model.complete(error=3)
    model.access(SBCS, True, (1 << 12) | (2 << 17))
    check('partial W1C', model.error, 2)
    model.access(SBDATA0, True, 0)
    check('error inhibits data write', (model.data, model.pending), (0xabcdef01, None))
    model.access(SBCS, True, ERROR | (2 << 17))
    model.access(SBADDRESS0, True, 0x201)
    model.access(SBDATA0, True, 0)
    check('alignment error', (model.error, model.pending), (3, None))
    rng = random.Random(17)
    cocotb.start_soon(Clock(dut.clk, 10, unit='ns').start())
    slave = Axi4MemSlave(dut, dut.clk, rng, prefix='s_axi_', aw_delay=3,
                         w_delay=3, ar_delay=3, b_latency=3, r_latency=3,
                         error_ranges=[(0x200, 0x204, 2), (0x300, 0x304, 3)])
    manager = Axi4Manager(dut, dut.clk, rng)
    cocotb.start_soon(slave.run())
    check('write response', await manager.write(0x100, [0x11223344, 0xaabbccdd], [15, 5], ident=3), (3, 0))
    check('read data', await manager.read(0x100, 2, ident=4), [(4, 0x11223344, 0, 0), (4, 0x00bb00dd, 0, 1)])
    check('SLVERR', await manager.write(0x200, [123], [15]), (0, 2))
    check('DECERR', (await manager.read(0x300, 1))[0][2], 3)
    check('error write', slave.mem.get(0x200), None)
    check('transactions', [t['channel'] for t in slave.transactions], ['aw', 'ar', 'aw', 'ar'])
    if not sb.final_check():
        raise AssertionError(str(sb.errors))

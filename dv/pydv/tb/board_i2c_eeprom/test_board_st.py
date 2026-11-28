# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
"""APB I2C controller exercised against ST serial EEPROM models."""
import os
from pathlib import Path
import cocotb
import pyuvm
from cocotb.triggers import Timer, FallingEdge, Edge
from cocotb.utils import get_sim_time
from magpie_dv import Covergroup
from test_board_i2c import EepromBase, START, STOP, READ, NACK, NOBYTE


class StMemory:
    def __init__(self, addr_bytes):
        self.size = 256 if addr_bytes == 1 else 32768
        self.page = 16 if addr_bytes == 1 else 64
        self.data = {}

    def write_page(self, address, values, protected=False):
        if not protected:
            for i, value in enumerate(values):
                self.data[(address // self.page) * self.page + (address + i) % self.page] = value

    def read(self, address, count=1):
        return [self.data[(address + i) % self.size] for i in range(count)]


class StBase(EepromBase):
    PERIOD_NS = 100
    TIMEOUT_NS = 30_000_000

    def build_model(self):
        self.addr_bytes = int(os.environ['PYDV_ST_ADDR_BYTES'])
        self.model = StMemory(self.addr_bytes)
        self.cg = Covergroup('board_st.operations', 'ST memory operations and bus speed')
        ops = ('byte', 'page_wrap', 'random', 'current', 'sequential', 'array_wrap', 'wc', 'busy', 'absent', 'id_read', 'id_lock', 'id_locked_read', 'timing_negative')
        self.cg.point('operation', {x: x for x in ops if self.addr_bytes == 2 or not x.startswith('id_')}, key='op')
        speeds = {'standard': 24, 'fast': 6}
        if self.addr_bytes == 2:
            speeds['fast_plus'] = 2
        self.cg.point('speed', speeds)
        self.cg.point('transfer', {'write': 'write', 'read': 'read'}, key='transfer')
        self.cg.cross('speed_transfer', ['speed', 'transfer'])

    async def setup_bus(self, div=24):
        await self.ral.write('CLKDIV', div)
        await self.ral.write('SCLT', 1 if div == 6 else (1 << 16 if div == 2 else 0))
        await self.ral.write('CTRL', 1)

    def addr(self, address):
        return list(address.to_bytes(self.addr_bytes, 'big'))

    async def write_mem(self, address, values, dev=0xa4):
        await self.commands([START | dev] + self.addr(address) + values[:-1] + [STOP | values[-1]])

    async def random_read(self, address, count=1, dev=0xa4):
        await self.commands([START | dev] + self.addr(address) + [START | (dev | 1)] + [READ] * (count - 1) + [READ | NACK | STOP])
        return [(await self.ral.read('RXDATA')) & 255 for _ in range(count)]

    async def ready(self):
        await Timer(5_100_000, unit='ns')

    async def nack_command(self, commands):
        for c in commands:
            await self.ral.write('CMD', c)
        for _ in range(10000):
            await Timer(10_000, unit='ns')
            status = await self.ral.read('INT_STAT')
            if status & 4:
                await self.ral.write('FIFO_CTRL', 1)
                await self.ral.write('INT_STAT', 4)
                await self.ral.write('CMD', NOBYTE | STOP)
                await self.poll_done()
                return True
            if status & 16:
                await self.ral.write('INT_STAT', 16)
                return False
        self.sb._err('timeout waiting for ACK or NACK')
        return False


@pyuvm.test()
class st_random_read(StBase):
    DIV = 24
    async def body(self):
        await self.setup_bus(self.DIV)
        for _ in range(self.cfg['scale']):
            address = self.rng.randrange(self.model.size)
            value = self.rng.randrange(256)
            await self.write_mem(address, [value])
            self.model.write_page(address, [value])
            self.cg.sample(op='byte', speed=self.DIV, transfer='write')
            await self.ready()
            self.check('random', self.model.read(address), await self.random_read(address))
            self.cg.sample(op='random', speed=self.DIV, transfer='read')


@pyuvm.test()
class st_fast_random_read(st_random_read):
    # 10 MHz PCLK: low = 2 * (6 + 1) * 100 ns = 1400 ns.
    DIV = 6
    LOW_MIN, HIGH_MIN, PERIOD_MIN = 1300, 600, 2500
    async def body(self):
        widths = []
        async def measure():
            previous = None
            level = None
            while True:
                await Edge(self.dut.scl)
                now = int(get_sim_time(unit='ns'))
                if previous is not None:
                    widths.append((level, now - previous))
                previous, level = now, int(self.dut.scl.value)
        observer = cocotb.start_soon(measure())
        await super().body()
        observer.cancel()
        self.check('fast.edges', True, bool(widths))
        for (level, width), (_, next_width) in zip(widths, widths[1:]):
            if not level and width + next_width < self.PERIOD_MIN:
                self.sb._err('SCL period %d ns below minimum %d ns' %
                             (width + next_width, self.PERIOD_MIN))
        for level, width in widths:
            if width < (self.HIGH_MIN if level else self.LOW_MIN):
                self.sb._err('fast SCL %s pulse %d ns violates minimum' % ('high' if level else 'low', width))


@pyuvm.test()
class st_fast_plus_random_read(st_fast_random_read):
    DIV = 2
    LOW_MIN, HIGH_MIN, PERIOD_MIN = 500, 260, 1000

    async def body(self):
        if self.addr_bytes == 2:
            await super().body()


@pyuvm.test()
class st_page_wrap(StBase):
    async def body(self):
        await self.setup_bus()
        address = self.model.page - 2
        values = [self.rng.randrange(256) for _ in range(4)]
        await self.write_mem(address, values)
        self.model.write_page(address, values)
        await self.ready()
        for a in (address, address + 1, 0, 1):
            self.check('page.%d' % a, self.model.read(a), await self.random_read(a))
        self.cg.sample(op='page_wrap')


@pyuvm.test()
class st_sequential_wrap(StBase):
    async def body(self):
        await self.setup_bus()
        for address in (self.model.size - 1, 0):
            value = self.rng.randrange(256)
            await self.write_mem(address, [value])
            self.model.write_page(address, [value])
            await self.ready()
        self.check('sequential', self.model.read(self.model.size - 1, 2), await self.random_read(self.model.size - 1, 2))
        self.cg.sample(op='sequential')
        self.cg.sample(op='array_wrap')
        await self.commands([START | 0xa4] + self.addr(0) + [NOBYTE | STOP])
        await self.commands([START | 0xa5, READ | NACK | STOP])
        self.check('current', self.model.read(0)[0], (await self.ral.read('RXDATA')) & 255)
        self.cg.sample(op='current')


@pyuvm.test()
class st_wc_absent(StBase):
    async def body(self):
        await self.setup_bus()
        address = self.rng.randrange(self.model.size)
        value = self.rng.randrange(256)
        await self.write_mem(address, [value])
        self.model.write_page(address, [value])
        await self.ready()
        await FallingEdge(self.clk)
        self.dut.wp.value = 1
        await self.cycles(10)
        nack = await self.nack_command([START | 0xa4] + self.addr(address) + [STOP | (value ^ 255)])
        self.check('wc.nack', True, nack)
        self.check('wc.data', self.model.read(address), await self.random_read(address))
        self.cg.sample(op='wc')
        self.check('absent.nack', True, await self.nack_command([START | 0xa0, NOBYTE | STOP]))
        self.cg.sample(op='absent')


@pyuvm.test()
class st_ack_poll(StBase):
    async def body(self):
        await self.setup_bus()
        value = self.rng.randrange(256)
        await self.write_mem(0x20, [value])
        self.model.write_page(0x20, [value])
        start = int(get_sim_time(unit='ns'))
        nacks = 0
        for _ in range(100):
            if not await self.nack_command([START | 0xa4, NOBYTE | STOP]):
                break
            nacks += 1
        else:
            self.sb._err('device stayed busy after 100 polls')
        elapsed = int(get_sim_time(unit='ns')) - start
        self.logger.info('ST ACK polling: %d NACKs; ready after %d ns', nacks, elapsed)
        self.check('busy.nacks', True, nacks > 0)
        self.check('busy.duration', True, 4_800_000 <= elapsed <= 5_500_000)
        self.check('busy.read', self.model.read(0x20), await self.random_read(0x20))
        self.cg.sample(op='busy')


@pyuvm.test()
class st_registers(StBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=('CTRL',))
        await self.reg_strobe_check(exclude=('CTRL',))
        await self.unmapped_check(8)
        await self.ral.write('STXDATA', 0x5a)
        self.check('stx.level', 1, ((await self.ral.read('STATUS')) >> 20) & 15)
        await self.ral.write('FIFO_CTRL', 4)


@pyuvm.test()
class st_identification(StBase):
    async def body(self):
        if self.addr_bytes == 1:
            return
        await self.setup_bus()
        address = 3
        value = self.rng.randrange(256)
        expected = {address: value}
        await self.write_mem(address, [value], dev=0xb4)
        await self.ready()
        self.check('id.read', [expected[address]], await self.random_read(address, dev=0xb4))
        self.cg.sample(op='id_read')
        await self.write_mem(0x400, [2], dev=0xb4)
        await self.ready()
        rejected = await self.nack_command([START | 0xb4] + self.addr(address) + [STOP | (value ^ 255)])
        self.check('id.lock_reject', True, rejected)
        self.cg.sample(op='id_lock')


@pyuvm.test()
class st_timing_negative(StBase):
    async def body(self):
        widths = []
        async def measure():
            while True:
                await FallingEdge(self.dut.scl)
                start = int(get_sim_time(unit='ns'))
                await Edge(self.dut.scl)
                widths.append(int(get_sim_time(unit='ns')) - start)
        observer = cocotb.start_soon(measure())
        await self.setup_bus(div=1 if self.addr_bytes == 2 else 3)
        await self.ral.write('CMD', START | 0xa0)
        await Timer(100_000, unit='ns')
        observer.cancel()
        self.check('timing.short_low', True, bool(widths) and min(widths) < (500 if self.addr_bytes == 2 else 1300))
        await FallingEdge(self.clk)
        self.dut.flush_checks.value = 1
        await self.cycles(2)
        diagnostic = 'Clock Pulse Width Low(tCLCH) violated'
        reported = diagnostic in Path('sim.log').read_text(errors='replace')
        self.check('timing.vendor_diagnostic', True, reported)
        if reported:
            self.cg.sample(op='timing_negative')

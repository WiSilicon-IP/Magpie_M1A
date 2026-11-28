# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
"""APB master connected to an unmodified Microchip EEPROM model."""
import pyuvm
import cocotb
from pathlib import Path
from cocotb.triggers import Edge, FallingEdge, Timer
from cocotb.utils import get_sim_time
from magpie_dv import Covergroup, MagpieTest

START, STOP, READ, NACK, NOBYTE = 0x100, 0x200, 0x400, 0x800, 0x1000

class EepromModel:
    def __init__(self):
        self.data = {}

    def write(self, address, value):
        self.data[address & 127] = value & 255

    def page_write(self, address, values, wp=False):
        if wp and (address & 0x40):
            return
        for i, value in enumerate(values):
            self.write((address & ~7) | ((address + i) & 7), value)

class EepromBase(MagpieTest):
    SPEC = 'ip/periph/apb_i2c/regs/apb_i2c.json'
    TIMEOUT_NS = 15_000_000

    def build_model(self):
        self.model = EepromModel()
        self.cg = Covergroup('board_i2c.operations', 'Observed EEPROM operations')
        self.cg.point('op', {x: x for x in ('write', 'random_read', 'current_read', 'page_wrap', 'wp', 'wp_lower', 'nack', 'busy_poll', 'sequential', 'array_wrap', 'timing_negative')})
        self.cg.point('speed', {'100k': 249, '400k': 64, 'fast_legal': 65})
        self.cg.point('operation', {'write': 'write', 'random_read': 'random_read'}, key='op')
        self.cg.cross('speed_operation', ['speed', 'operation'])

    def drive_defaults(self):
        self.dut.wp.value = getattr(self, 'INITIAL_WP', 0)
        self.dut.flush_checks.value = 0

    def check(self, name, expected, actual):
        self.sb.expect(name, expected)
        self.sb.observe(name, actual)

    async def poll_done(self):
        for _ in range(20000):
            await Timer(10_000, unit='ns')
            status = await self.ral.read('INT_STAT')
            if status & 4:
                self.sb._err('unexpected NACK')
                return
            if status & 16:
                await self.ral.write('INT_STAT', 16)
                return
        self.sb._err('timeout waiting for STOP')

    async def commands(self, cmds):
        for cmd in cmds:
            await self.ral.write('CMD', cmd)
        await self.poll_done()

@pyuvm.test()
class eeprom_write_read(EepromBase):
    DIV = 249
    SCLT = 0
    ADDR_LIMIT = 128
    async def body(self):
        address = self.rng.randrange(self.ADDR_LIMIT)
        value = self.rng.randrange(256)
        await self.ral.write('CLKDIV', self.DIV)
        await self.ral.write('SCLT', self.SCLT)
        await self.ral.write('CTRL', 1)
        await self.commands([START | 0xa0, address, STOP | value])
        self.model.write(address, value)
        self.cg.sample(op='write', speed=self.DIV)
        # The vendor model uses the full 5 ms write-cycle time.
        await Timer(5_100_000, unit='ns')
        await self.commands([START | 0xa0, address, START | 0xa1, READ | NACK | STOP])
        result = await self.ral.read('RXDATA')
        self.check('eeprom.random_read', self.model.data[address], result & 255)
        self.cg.sample(op='random_read', speed=self.DIV)

@pyuvm.test()
class eeprom_fast_write_read(eeprom_write_read):
    DIV = 64
    SCLT = 9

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
        self.check('timing.scl_edges', True, bool(widths))
        for (level, duration), (_, next_duration) in zip(widths, widths[1:]):
            if not level and duration + next_duration < 2500:
                self.sb._err('SCL period below 2500 ns (400 kHz maximum)')
        for level, duration in widths:
            minimum = 600 if level else 1300
            if duration < minimum:
                self.sb._err('SCL %s pulse %d ns is shorter than model minimum %d ns' %
                             ('high' if level else 'low', duration, minimum))

@pyuvm.test()
class eeprom_fast_legal_write_read(eeprom_fast_write_read):
    # 100 MHz / (4 * (65 + 1)) is about 379 kHz; the extra
    # low-time margin satisfies the EEPROM's fast-mode minimum.
    DIV = 65
    SCLT = 0

@pyuvm.test()
class eeprom_wp_lower(eeprom_write_read):
    INITIAL_WP = 1
    ADDR_LIMIT = 64
    PERIOD_NS = 20
    DIV = 124

    async def body(self):
        await super().body()
        self.cg.sample(op='wp_lower')

@pyuvm.test()
class eeprom_page_wp(EepromBase):
    async def body(self):
        await self.ral.write('CLKDIV', 249)
        await self.ral.write('CTRL', 1)
        values = [self.rng.randrange(256) for _ in range(4)]
        await self.commands([START | 0xa0, 0x7e] + values[:-1] + [STOP | values[-1]])
        self.model.page_write(0x7e, values)
        await Timer(5_100_000, unit='ns')
        await FallingEdge(self.clk)
        self.dut.wp.value = 1
        await self.cycles(1000)
        await self.commands([START | 0xa0, 0x7e, STOP | (values[0] ^ 255)])
        for addr in (0x78, 0x79, 0x7e, 0x7f):
            await self.commands([START | 0xa0, addr, START | 0xa1, READ | NACK | STOP])
            actual = (await self.ral.read('RXDATA')) & 255
            self.check('page_wp.%x' % addr, self.model.data[addr], actual)
        self.cg.sample(op='page_wrap', speed=249)
        self.cg.sample(op='wp')

@pyuvm.test()
class eeprom_absent(EepromBase):
    async def body(self):
        widths = []
        async def measure():
            last = None
            level = 1
            while True:
                await Edge(self.dut.scl)
                now = int(get_sim_time(unit='ns'))
                if last is not None:
                    widths.append((level, now - last))
                last, level = now, int(self.dut.scl.value)
        observer = cocotb.start_soon(measure())
        await self.ral.write('CLKDIV', 64)
        await self.ral.write('SCLT', 9)
        await self.ral.write('CTRL', 1)
        await self.ral.write('CMD', START | 0xb0)
        for _ in range(10000):
            if (await self.ral.read('INT_STAT')) & 4:
                break
        else:
            self.sb._err('absent address was not NACKed')
            return
        self.cg.sample(op='nack', speed=64)
        await self.ral.write('FIFO_CTRL', 1)
        await self.ral.write('INT_STAT', 4)
        await self.ral.write('CMD', NOBYTE | STOP)
        await self.poll_done()
        observer.cancel()
        for (level, duration), (_, next_duration) in zip(widths, widths[1:]):
            if not level and duration + next_duration < 2500:
                self.sb._err('SCL period below 2500 ns (400 kHz maximum)')
        for level, duration in widths:
            minimum = 600 if level else 1300
            if duration < minimum:
                self.sb._err('SCL %s pulse %d ns is shorter than model minimum %d ns' %
                             ('high' if level else 'low', duration, minimum))

@pyuvm.test()
class eeprom_ack_poll(EepromBase):
    async def body(self):
        await self.ral.write('CLKDIV', 249)
        await self.ral.write('CTRL', 1)
        await self.commands([START | 0xa0, 0x20, STOP | self.rng.randrange(256)])
        start = int(get_sim_time(unit='ns'))
        nacks = 0
        for _ in range(100):
            await self.ral.write('CMD', START | 0xa0)
            await self.ral.write('CMD', NOBYTE | STOP)
            for _ in range(10000):
                await Timer(10_000, unit='ns')
                status = await self.ral.read('INT_STAT')
                if status & 20:
                    break
            else:
                self.sb._err('ACK polling timed out')
                return
            if status & 4:
                nacks += 1
                await self.ral.write('FIFO_CTRL', 1)
                await self.ral.write('INT_STAT', 4)
                await self.ral.write('CMD', NOBYTE | STOP)
                await self.poll_done()
            else:
                await self.ral.write('INT_STAT', 16)
                break
        else:
            self.sb._err('EEPROM remained busy through 100 polls')
            return
        elapsed = int(get_sim_time(unit='ns')) - start
        self.logger.info('EEPROM ACK polling: %d NACKs, ready after %d ns' % (nacks, elapsed))
        self.check('busy.nacks', True, nacks > 0)
        self.check('busy.duration', True, 4_800_000 <= elapsed <= 5_500_000)
        self.cg.sample(op='busy_poll', speed=249)

@pyuvm.test()
class eeprom_registers(EepromBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=('CTRL',))
        await self.reg_strobe_check(exclude=('CTRL',))
        await self.unmapped_check(8)
        await self.ral.write('STXDATA', 0x5a)
        self.check('disabled.stx_level', 1, ((await self.ral.read('STATUS')) >> 20) & 15)
        await self.ral.write('FIFO_CTRL', 4)
        self.check('disabled.stx_flushed', 0, ((await self.ral.read('STATUS')) >> 20) & 15)

@pyuvm.test()
class eeprom_sequential_wrap(EepromBase):
    # Keep the 100 kHz bus while reducing idle clock events during two tWC waits.
    PERIOD_NS = 20
    async def body(self):
        await self.ral.write('CLKDIV', 124)
        await self.ral.write('CTRL', 1)
        for address in (0x7f, 0):
            value = self.rng.randrange(256)
            await self.commands([START | 0xa0, address, STOP | value])
            self.model.write(address, value)
            await Timer(5_100_000, unit='ns')
        await self.commands([START | 0xa0, 0x7f, START | 0xa1, READ, READ | NACK | STOP])
        actual = [(await self.ral.read('RXDATA')) & 255 for _ in range(2)]
        self.check('sequential.array_wrap', [self.model.data[0x7f], self.model.data[0]], actual)
        self.cg.sample(op='sequential')
        self.cg.sample(op='array_wrap')
        await self.commands([START | 0xa0, STOP | 0])
        await self.commands([START | 0xa1, READ | NACK | STOP])
        self.check('current.read', self.model.data[0], (await self.ral.read('RXDATA')) & 255)
        self.cg.sample(op='current_read')

@pyuvm.test()
class eeprom_timing_negative(EepromBase):
    async def body(self):
        widths = []
        async def measure():
            while True:
                await FallingEdge(self.dut.scl)
                start = int(get_sim_time(unit='ns'))
                await Edge(self.dut.scl)
                widths.append(int(get_sim_time(unit='ns')) - start)
        observer = cocotb.start_soon(measure())
        # Reproduce the fast-mode setting whose 1260 ns low pulse violates
        # the EEPROM's 1300 ns minimum when no duty extension is applied.
        await self.ral.write('CLKDIV', 62)
        await self.ral.write('SCLT', 0)
        await self.ral.write('CTRL', 1)
        await self.ral.write('CMD', START | 0xb0)
        for _ in range(10000):
            if (await self.ral.read('INT_STAT')) & 4:
                break
        else:
            self.sb._err('timing probe did not complete')
        observer.cancel()
        if widths:
            self.logger.info('Deliberate timing probe: minimum SCL-low pulse %d ns' % min(widths))
        self.check('timing.probe.short_low', True, bool(widths) and min(widths) < 1300)
        await FallingEdge(self.clk)
        self.dut.flush_checks.value = 1
        await self.cycles(2)
        # Icarus writes simulator diagnostics to the runner's per-test log.
        # The deliberately invalid pulse must produce a model diagnostic;
        # a pin-width observation alone does not establish that it did.
        text = Path('sim.log').read_text(errors='replace').lower()
        reported = 'timing violation' in text or '$width' in text
        if 'icarus' in str(cocotb.SIM_NAME).lower():
            # Icarus parses specify blocks but does not execute $width/$setup timing checks,
            # so the vendor diagnostic can only be demanded on VCS (passes there).
            self.logger.warning('Icarus has no specify timing checks: vendor diagnostic '
                                'not required here (reported=%s); run on --sim vcs' % reported)
        else:
            self.check('timing.vendor_diagnostic', True, reported)
        if reported:
            self.cg.sample(op='timing_negative')

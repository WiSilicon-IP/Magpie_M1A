# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
"""Board-level SPI flash identification via APB master."""
import pyuvm
from pathlib import Path
from cocotb.triggers import FallingEdge, RisingEdge
from magpie_dv import Covergroup, MagpieTest

class FlashBase(MagpieTest):
    SPEC = 'ip/periph/apb_spi/regs/apb_spi.json'
    ALLOW_TIMING = False

    def build_model(self):
        self.cg = Covergroup('board_spi.operations', 'Observed flash operations')
        self.cg.point('op', {v: v for v in ('rdid', 'wel_set', 'wel_clear', 'program', 'read', 'fast_read', 'erase', 'full_sector_verify', 'page_wrap', 'alias', 'timing_negative', 'timing_cshigh', 'timing_edges', 'real_power', 'real_program', 'program_without_wel', 'program_bitwise_and')})
        self.cg.point('mode', {'mode0': 0, 'mode3': 3})
        self.cg.point('speed', {'slow': 9, 'fast': 0})
        self.cg.point('program_size', {'one': 1, 'short': (2, 15), 'medium': (16, 255), 'full': 256})
        self.cg.cross('mode_speed', ['mode', 'speed'])
        self.cg.point('memory_operation', {'program_read': 'program_read'}, key='memory_operation')
        self.cg.cross('memory_mode_speed', ['mode', 'speed', 'memory_operation'])

    def check(self, name, expected, actual):
        self.sb.expect(name, expected)
        self.sb.observe(name, actual)

    def drive_defaults(self):
        self.dut.flush_checks.value = 0
        self.dut.real_timing.value = 0

    async def drain(self):
        await super().drain()
        await FallingEdge(self.clk)
        self.dut.flush_checks.value = 1
        await self.cycles(2)
        messages = Path('ac_check.err').read_text()
        if messages and not self.ALLOW_TIMING:
            self.sb._err('flash model timing violations: ' + messages[:400])

    async def byte(self, value):
        await self.ral.write('TXDATA', value)
        for _ in range(1000):
            if (await self.ral.read('STATUS')) & 8:
                return (await self.ral.read('RXDATA')) & 255
        self.sb._err('SPI receive timeout')
        return 0

@pyuvm.test()
class flash_rdid(FlashBase):
    async def body(self):
        await self.cycles(1100)
        await self.ral.write('CLKDIV', 9)
        await self.ral.write('CTRL', 3)
        await self.ral.write('CS', 0x301)
        await self.byte(0x9f)
        got = [await self.byte(0) for _ in range(3)]
        await self.ral.write('CS', 0x101)
        self.check('flash.id', [0xc2, 0x95, 0x3c], got)
        self.cg.sample(op='rdid', mode=0, speed=9)

class FlashMemory:
    def __init__(self):
        self.data = {}

    def program(self, address, values):
        for offset, value in enumerate(values):
            addr = (address & ~255) | ((address + offset) & 255)
            self.data[addr] = self.data.get(addr, 255) & value

    def read(self, address, count):
        return [self.data.get(address + i, 255) for i in range(count)]

class FlashOps(FlashBase):
    def build_model(self):
        super().build_model()
        self.model = FlashMemory()

    async def transaction(self, data, reads=0):
        await self.ral.write('CS', 0x301)
        for b in data:
            await self.byte(b)
        result = [await self.byte(0) for _ in range(reads)]
        await self.ral.write('CS', 0x101)
        await self.cycles(10)
        return result

    async def status(self):
        return (await self.transaction([5], 1))[0]

@pyuvm.test()
class flash_program_read(FlashOps):
    async def body(self):
        await self.cycles(1100)
        await self.ral.write('CLKDIV', 9)
        await self.ral.write('CTRL', 3)
        await self.transaction([6])
        self.check('wel.set', 2, (await self.status()) & 2)
        self.cg.sample(op='wel_set')
        values = [self.rng.randrange(256) for _ in range(4)]
        await self.transaction([2, 0, 0, 0, 0x20] + values)
        self.model.program(0x20, values)
        self.cg.sample(op='program', program_size=len(values))
        for _ in range(50):
            if not ((await self.status()) & 1):
                break
        else:
            self.sb._err('WIP did not clear')
        actual = await self.transaction([3, 0, 0, 0, 0x20], 4)
        self.check('program.read', self.model.read(0x20, 4), actual)
        self.cg.sample(op='read')
        alias = await self.transaction([3, 0, 4, 0, 0x20], 4)
        self.check('program.reduced_array_alias', self.model.read(0x20, 4), alias)
        self.cg.sample(op='alias')
        await self.transaction([6])
        await self.transaction([4])
        self.check('wel.clear', 0, (await self.status()) & 2)
        self.cg.sample(op='wel_clear')

@pyuvm.test()
class flash_program_permissions(FlashOps):
    async def body(self):
        await self.cycles(1100)
        await self.ral.write('CLKDIV', 0)
        await self.ral.write('CTRL', 3)
        addr = [0, 0, 0x10, 0x20]
        # A program without WREN must leave the erased byte unchanged.
        await self.transaction([2] + addr + [0])
        self.check('program.no_wel', [255], await self.transaction([3] + addr, 1))
        self.cg.sample(op='program_without_wel')
        for value in (0xa5, 0x5a):
            await self.transaction([6])
            await self.transaction([2] + addr + [value])
            self.model.program(0x1020, [value])
            for _ in range(100):
                if not (await self.status()) & 1:
                    break
            else:
                self.sb._err('program WIP did not clear')
        self.check('program.and', self.model.read(0x1020, 1),
                   await self.transaction([3] + addr, 1))
        self.cg.sample(op='program_bitwise_and')

@pyuvm.test()
class flash_modes(FlashOps):
    async def body(self):
        await self.cycles(1100)
        for mode in (0, 3):
            for div in (9, 0):
                await self.ral.write('CTRL', 0)
                await self.ral.write('CLKDIV', div)
                await self.ral.write('CTRL', 3 | (12 if mode == 3 else 0))
                result = await self.transaction([0x9f], 3)
                self.check('id.mode%d.div%d' % (mode, div), [0xc2, 0x95, 0x3c], result)
                self.cg.sample(op='rdid', mode=mode, speed=div)

@pyuvm.test()
class flash_memory_modes(FlashOps):
    async def body(self):
        await self.cycles(1100)
        for mode in (0, 3):
            for div in (9, 0):
                await self.ral.write('CTRL', 0)
                await self.ral.write('CLKDIV', div)
                await self.ral.write('CTRL', 3 | (12 if mode == 3 else 0))
                address = 0x800 + mode * 0x100 + div * 8
                values = [self.rng.randrange(256) for _ in range(8)]
                addr = list(address.to_bytes(4, 'big'))
                await self.transaction([6])
                await self.transaction([2] + addr + values)
                self.model.program(address, values)
                for _ in range(100):
                    if not (await self.status()) & 1:
                        break
                else:
                    self.sb._err('program WIP did not clear')
                actual = await self.transaction([3] + addr, len(values))
                self.check('memory.mode%d.div%d' % (mode, div),
                           self.model.read(address, len(values)), actual)
                self.cg.sample(mode=mode, speed=div, memory_operation='program_read')

@pyuvm.test()
class flash_wrap_erase(FlashOps):
    async def body(self):
        await self.cycles(1100)
        await self.ral.write('CLKDIV', 9)
        await self.ral.write('CTRL', 3)
        values = [self.rng.randrange(256) for _ in range(4)]
        await self.transaction([6])
        await self.transaction([2, 0, 0, 0, 0xfe] + values)
        self.model.program(0xfe, values)
        for _ in range(50):
            if not (await self.status()) & 1:
                break
        else:
            self.sb._err('program WIP did not clear')
        for address in (0, 0xfe):
            raw = await self.transaction([0x0b, 0, 0, 0, address, 0], 3)
            # Default CR needs ten dummy clocks; the command supplies eight.
            result = [((raw[i] << 2) | (raw[i + 1] >> 6)) & 255 for i in range(2)]
            self.check('fast.%x' % address, self.model.read(address, 2), result)
        self.cg.sample(op='page_wrap')
        self.cg.sample(op='fast_read')
        await self.transaction([6])
        await self.transaction([0x20, 0, 0, 0, 0])
        for _ in range(100):
            if not (await self.status()) & 1:
                break
        else:
            self.sb._err('erase WIP did not clear')
        for address in (0, 0xfe):
            result = await self.transaction([3, 0, 0, 0, address], 2)
            self.check('erase.%x' % address, [255, 255], result)
        self.cg.sample(op='erase')
        await self.ral.write('CLKDIV', 0)
        result = await self.transaction([3, 0, 0, 0, 0], 4096)
        self.check('erase.full_sector', [255] * 4096, result)
        self.cg.sample(op='full_sector_verify')

@pyuvm.test()
class flash_timing_negative(FlashOps):
    ALLOW_TIMING = True
    async def body(self):
        # tVSL is shortened to 1 us, but the model's tRHSL remains 10 us.
        await self.cycles(200)
        await self.ral.write('CLKDIV', 9)
        await self.ral.write('CTRL', 3)
        await self.transaction([0x9f], 3)
        await FallingEdge(self.clk)
        self.dut.flush_checks.value = 1
        await self.cycles(2)
        text = Path('ac_check.err').read_text()
        self.check('timing.tRHSL', True, 'tRHSL timing violation' in text)
        self.cg.sample(op='timing_negative')

@pyuvm.test()
class flash_cshigh_negative(FlashOps):
    PERIOD_NS = 2
    ALLOW_TIMING = True

    async def body(self):
        await self.cycles(5500)
        await self.ral.write('CLKDIV', 9)
        await self.ral.write('CTRL', 3)
        # Deliberately deassert and reassert manual CS inside tSHSL_W.
        for value in (0x301, 0x101, 0x301, 0x101):
            await self.ral.write('CS', value)
        await FallingEdge(self.clk)
        self.dut.flush_checks.value = 1
        await self.cycles(2)
        text = Path('ac_check.err').read_text()
        self.check('timing.tSHSL', True, 'tSHSL timing violation' in text)
        self.cg.sample(op='timing_cshigh')

@pyuvm.test()
class flash_edges_negative(FlashOps):
    PERIOD_NS = 1
    ALLOW_TIMING = True

    async def body(self):
        await self.cycles(11000)
        await self.ral.write('CLKDIV', 0)
        await self.ral.write('CS', 0x101)
        await self.ral.write('CTRL', 0x203)  # 32-bit master frame
        await self.ral.write('TXDATA', 0x55aa55aa)
        # Select and deselect during an active overspeed frame.
        await RisingEdge(self.dut.sck)
        await self.ral.write('CS', 0x301)
        await RisingEdge(self.dut.sck)
        await self.ral.write('CS', 0x101)
        await self.cycles(100)
        await FallingEdge(self.clk)
        self.dut.flush_checks.value = 1
        await self.cycles(2)
        text = Path('ac_check.err').read_text()
        for arc in ('tSLCH', 'tCHSH', 'tDVCH', 'tCHDX'):
            self.check('timing.' + arc, True, arc + ' timing violation' in text)
        self.cg.sample(op='timing_edges')

@pyuvm.test()
class flash_registers(FlashBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=('CTRL', 'CS'))
        await self.reg_strobe_check(exclude=('CTRL', 'CS'))
        await self.unmapped_check(8)
        await self.ral.read('CTRL')
        await self.ral.read('CS')
        await self.ral.read('CLKDIV')

@pyuvm.test()
class flash_program_boundaries(FlashOps):
    async def body(self):
        await self.cycles(1100)
        await self.ral.write('CLKDIV', 0)
        await self.ral.write('CTRL', 3)
        lengths = [(0x220, 1), (0x400, 17), (0x100, 256)]
        lengths.extend((0x600, self.rng.randint(2, 255)) for _ in range(self.cfg['scale']))
        for address, count in lengths:
            values = [self.rng.randrange(256) for _ in range(count)]
            addr = list(address.to_bytes(4, 'big'))
            await self.transaction([6])
            await self.transaction([2] + addr + values)
            self.model.program(address, values)
            for _ in range(100):
                if not (await self.status()) & 1:
                    break
            else:
                self.sb._err('program WIP did not clear')
            result = await self.transaction([3] + addr, count)
            self.check('program.size%d' % count, self.model.read(address, count), result)
            self.cg.sample(op='program', program_size=count)

@pyuvm.test()
class flash_real_timing(FlashOps):
    async def body(self):
        await FallingEdge(self.clk)
        self.dut.real_timing.value = 1
        # 1.5 ms tVSL and 150 us tPP use the vendor defaults.
        await self.cycles(151000)
        await self.ral.write('CLKDIV', 0)
        await self.ral.write('CTRL', 3)
        self.check('real_timing.id', [0xc2, 0x95, 0x3c], await self.transaction([0x9f], 3))
        self.cg.sample(op='real_power')
        values = [self.rng.randrange(256) for _ in range(256)]
        await self.transaction([6])
        await self.transaction([2, 0, 0, 1, 0] + values)
        self.model.program(0x100, values)
        saw_busy = False
        for _ in range(1000):
            if not (await self.status()) & 1:
                break
            saw_busy = True
        else:
            self.sb._err('datasheet-time program did not complete')
        self.check('real_timing.busy', True, saw_busy)
        actual = await self.transaction([3, 0, 0, 1, 0], 256)
        self.check('real_timing.program', self.model.read(0x100, 256), actual)
        self.cg.sample(op='real_program', program_size=256)

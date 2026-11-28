# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""APB I2C verification; register and bus behaviour are derived from the manual."""
import os
import cocotb
import pyuvm
from cocotb.triggers import FallingEdge, RisingEdge, ReadOnly
from magpie_dv import Covergroup, MagpieTest
from magpie_dv.agents.i2c import I2cMonitor, I2cSlaveBfm, I2cMasterBfm

START, STOP, READ, NACK, NOBYTE = 0x100, 0x200, 0x400, 0x800, 0x1000


class I2cModel:
    def __init__(self):
        self.cmd, self.stx = [], []

    @staticmethod
    def timing(div, low, high):
        q = div + 1
        return {'low': 2 * q + low, 'high_min': 2 * q + high,
                'setup': 2 * q + low if low or high else q,
                'bus_free': 2 * q + low}

    def push(self, name, data):
        fifo = self.cmd if name == 'CMD' else self.stx
        if len(fifo) < 8:
            fifo.append(data & (0x1fff if name == 'CMD' else 0xff))

    def flush(self, value):
        if value & 1:
            self.cmd.clear()
        if value & 4:
            self.stx.clear()


class I2cBase(MagpieTest):
    SPEC = 'ip/periph/apb_i2c/regs/apb_i2c.json'

    def build_model(self):
        self.model = I2cModel()
        self.mon = I2cMonitor(self.dut, self.clk, self.sb,
                              lambda: (self.ral["CLKDIV"].mirror, self.ral["SCLT"].mirror & 0xffff, self.ral["SCLT"].mirror >> 16) if
                              self.ral["CTRL"].mirror == 1 else None)
        self.disabled_fifos = {"CMD": 0, "STXDATA": 0}
        self.fifo_valid = True
        self.cg = Covergroup('i2c.fifo', 'FIFO level boundaries and flush')
        self.cg.point('fifo', {'cmd': 'cmd', 'stx': 'stx'})
        self.cg.point('level', {'empty': 0, 'partial': (1, 7), 'full': 8})
        self.cg.cross('fifo_level', ['fifo', 'level'])
        self.cg.point('flush', {'cmd': 1, 'stx': 4})
        self.beh = Covergroup('i2c.behaviour', 'Observed protocol and interrupt outcomes')
        self.beh.point('event', {x: x for x in ('write', 'read', 'restart', 'nack_address', 'nack_data', 'stretch', 'arbitration', 'slave_write', 'slave_read', 'stxreq', 'irq', 'rx_full', 's_rx_full')})
        self.arb_cov = Covergroup('i2c.arbitration', 'Competing master arbitration')
        self.arb_cov.point('bit', {str(i): i for i in range(8)})
        self.arb_cov.point('phase', {'address': 'address', 'data': 'data'})
        self.arb_cov.point('winner', {'dut': 'dut', 'bfm': 'bfm'})
        self.arb_cov.cross('bit_phase_winner', ['bit', 'phase', 'winner'])
        self.timing_cov = Covergroup('i2c.sclt', 'SCLT timing settings')
        self.timing_cov.point('low', {'zero': 0, 'small': (1, 15), 'large': (16, 65535)})
        self.timing_cov.point('high', {'zero': 0, 'small': (1, 15), 'large': (16, 65535)})
        self.timing_cov.cross('low_high', ['low', 'high'])
        self.halt_pins = None
        self.idle_pins = True

    def connect_model(self):
        def written(reg, item):
            if reg.name == 'CMD':
                self.idle_pins = False
            if reg.name == "CTRL":
                if reg.mirror & 3:
                    self.fifo_valid = False
                return
            if not (self.ral["CTRL"].mirror & 3) and item.strb:
                if reg.name in self.disabled_fifos and self.fifo_valid:
                    self.disabled_fifos[reg.name] = min(8, self.disabled_fifos[reg.name] + 1)
                elif reg.name == "FIFO_CTRL" and (item.strb & 1):
                    if item.data & 1: self.disabled_fifos["CMD"] = 0
                    if item.data & 4: self.disabled_fifos["STXDATA"] = 0
                    if (item.data & 5) == 5: self.fifo_valid = True
        for name in ("CTRL", "CMD", "STXDATA", "FIFO_CTRL"):
            self.ral.write_hooks[name] = written

        def status(reg, item):
            if not (self.ral['CTRL'].mirror & 2):
                self.idle_pins = not (item.rdata & 0xf003)
            if not self.fifo_valid or self.ral["CTRL"].mirror & 3:
                return None
            cmd, stx = self.disabled_fifos["CMD"], self.disabled_fifos["STXDATA"]
            return ((cmd << 12) | (stx << 20) | (4 if cmd == 0 else 0)
                    | (8 if cmd == 8 else 0) | (64 if stx == 0 else 0),
                    0x00f0f04c)
        self.ral.read_hooks["STATUS"] = status

    def drive_defaults(self):
        for n in ('bfm_scl_low', 'bfm_sda_low', 'bfm2_scl_low', 'bfm2_sda_low'):
            getattr(self.dut, n).value = 0

    async def post_reset(self):
        cocotb.start_soon(self.mon.run())
        cocotb.start_soon(self.check_pins())

    async def check_pins(self):
        corrupted = False
        disabled_clocks = 0
        previous = None
        while True:
            await RisingEdge(self.clk)
            await ReadOnly()
            disabled_clocks = disabled_clocks + 1 if not (self.ral['CTRL'].mirror & 1) else 0
            for line in ("scl", "sda"):
                oe = int(getattr(self.dut, line + "_oe").value)
                pin = int(getattr(self.dut, line).value)
                expected = int(not (oe or int(getattr(self.dut, "bfm_" + line + "_low").value)
                                    or int(getattr(self.dut, "bfm2_" + line + "_low").value)))
                if os.getenv("PYDV_I2C_CORRUPT_CHECK") and not corrupted:
                    expected ^= 1
                    corrupted = True
                if pin != expected:
                    self.sb._err("%s wired-AND: expected %d observed %d" % (line, expected, pin))
                if int(getattr(self.dut, line + "_o").value):
                    self.sb._err("%s open-drain output drove a one" % line)
                if disabled_clocks > 3 and oe:
                    self.sb._err('%s output enabled while controller disabled' % line)
                if self.idle_pins and not (self.ral['CTRL'].mirror & 2) and oe:
                    self.sb._err('%s output enabled while master is idle' % line)
            sample = (int(self.dut.scl.value), int(self.dut.sda.value),
                      int(self.dut.sda_oe.value), int(self.dut.bfm_sda_low.value),
                      int(self.dut.bfm2_sda_low.value))
            if previous and previous[0] and sample[0] and previous[1] != sample[1]:
                # On an SCL-high SDA transition, only a master may issue a
                # START or STOP. In slave mode BFM1 is the external master.
                master_changed = (previous[4] != sample[4] or
                                  (previous[3] != sample[3] if self.ral['CTRL'].mirror & 2
                                   else previous[2] != sample[2]))
                if not master_changed:
                    self.sb._err('SDA changed while SCL high without a master START/STOP')
            previous = sample
            if not int(self.dut.psel.value) and self.ral["INT_EN"].mirror == 0:
                if int(self.dut.irq_o.value):
                    self.sb._err("irq asserted with all interrupt enables clear")
            if self.halt_pins is not None:
                for line, expected in zip(('scl', 'sda'), self.halt_pins):
                    actual = int(getattr(self.dut, line + '_oe').value)
                    if actual != expected:
                        self.sb._err('%s OE during halt: expected %d observed %d' % (line, expected, actual))

    def check(self, name, expected, actual):
        self.sb.expect(name, expected)
        self.sb.observe(name, actual)
        events = {"bus.stop": "write", "read.acks": "read", "repeated.starts": "restart", "stretch.period": "stretch", "arb.clear": "arbitration", "slave.rx": "slave_write", "slave.tx": "slave_read", "irq.cmde": "irq", "stxreq.active": "stxreq"}
        if expected == actual and name in events:
            self.beh.sample(event=events[name])
        if expected == actual and name == "halt.pending":
            self.beh.sample(event="nack_address" if expected == 2 else "nack_data")

    async def check_fifo(self):
        await self.cycles(3)
        status = await self.ral.read('STATUS')
        for name, fifo, shift in (('cmd', self.model.cmd, 12), ('stx', self.model.stx, 20)):
            self.check(name + '.level', len(fifo), (status >> shift) & 15)
            self.cg.sample(fifo=name, level=len(fifo))
        self.check('cmd.empty', not self.model.cmd, bool(status & 4))
        self.check('cmd.full', len(self.model.cmd) == 8, bool(status & 8))
        self.check('stx.empty', not self.model.stx, bool(status & 64))

    async def poll(self, mask, limit=1000):
        for _ in range(limit):
            v = await self.ral.read('INT_STAT')
            if v & mask:
                return v
        self.sb._err('timed out waiting for INT_STAT %#x' % mask)
        return 0


@pyuvm.test()
class i2c_regs(I2cBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=('CTRL',))
        await self.reg_strobe_check(exclude=('CTRL',))
        await self.unmapped_check(16)
        await self.ral.write('INT_EN', 1)
        await self.cycles(3)
        self.check('irq.cmde', 1, int(self.dut.irq_o.value))
        await self.ral.write('INT_EN', 0)
        await self.cycles(3)
        self.check('irq.disabled', 0, int(self.dut.irq_o.value))


@pyuvm.test()
class i2c_fifo_flush(I2cBase):
    async def body(self):
        await self.check_fifo()
        for i in range(9):
            for reg in ('CMD', 'STXDATA'):
                value = self.rng.getrandbits(8)
                await self.ral.write(reg, value)
                self.model.push(reg, value)
            await self.check_fifo()
        for mask in (1, 4):
            await self.ral.write('FIFO_CTRL', mask)
            self.model.flush(mask)
            self.cg.sample(flush=mask)
            await self.check_fifo()


@pyuvm.test()
class i2c_master_write(I2cBase):
    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52)
        cocotb.start_soon(slave.run())
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        await self.ral.write('CMD', START | 0xa4)
        await self.ral.write('CMD', STOP | 0x5a)
        await self.poll(0x10)
        await self.cycles(30)
        self.check('slave.received', [0x5a], slave.received)
        self.check('bus.bytes', [('byte', 0xa4, True), ('byte', 0x5a, True)],
                   [e for e in self.mon.events if e[0] == 'byte'])
        self.check('bus.stop', True, ('stop',) in self.mon.events)


@pyuvm.test()
class i2c_master_read(I2cBase):
    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52, read_data=[0xa5, 0x3c])
        cocotb.start_soon(slave.run())
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        for cmd in (START | 0xa5, READ, READ | NACK | STOP):
            await self.ral.write('CMD', cmd)
        await self.poll(0x10)
        self.check('rx.first', 0xa5, await self.ral.read('RXDATA'))
        self.check('rx.last', 0x3c, await self.ral.read('RXDATA'))
        await self.cycles(20)
        self.check('read.acks', [('byte', 0xa5, True), ('byte', 0xa5, True), ('byte', 0x3c, False)],
                   [e for e in self.mon.events if e[0] == 'byte'])


@pyuvm.test()
class i2c_repeated_start(I2cBase):
    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52, read_data=[0x69])
        cocotb.start_soon(slave.run())
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        for cmd in (START | 0xa4, 0x11, START | 0xa5, READ | NACK | STOP):
            await self.ral.write('CMD', cmd)
        await self.poll(0x10)
        self.check('repeated.rx', 0x69, await self.ral.read('RXDATA'))
        self.check('repeated.starts', 2, self.mon.events.count(('start',)))
        self.check('repeated.write', [0x11], slave.received)


class NackBase(I2cBase):
    nack_index = 0
    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52,
                            ack=lambda index, byte: index != self.nack_index)
        cocotb.start_soon(slave.run())
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        await self.ral.write('INT_EN', 4)
        for cmd in (START | 0xa4, 0x5a, 0x33):
            await self.ral.write('CMD', cmd)
        await self.poll(4)
        self.halt_pins = (1, 0)  # NACK holds SCL low, SDA released
        await self.cycles(100)
        status = await self.ral.read('STATUS')
        self.check('halt.pending', 2 - self.nack_index, (status >> 12) & 15)
        self.check('nack.irq', 1, int(self.dut.irq_o.value))
        await self.ral.write('FIFO_CTRL', 1)
        self.halt_pins = None
        await self.ral.write('INT_STAT', 4)
        await self.ral.write('CMD', NOBYTE | STOP)
        await self.poll(0x10)
        await self.cycles(20)
        self.check('recovery.stop', True, ('stop',) in self.mon.events)
        self.check('recovery.nack', 0, (await self.ral.read('INT_STAT')) & 4)


@pyuvm.test()
class i2c_nack_addr(NackBase):
    nack_index = 0


@pyuvm.test()
class i2c_nack_data(NackBase):
    nack_index = 1


@pyuvm.test()
class i2c_clock_stretch(I2cBase):
    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52, stretch=100)
        cocotb.start_soon(slave.run())
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        await self.ral.write('CMD', START | 0xa4)
        await self.ral.write('CMD', STOP | 0x55)
        await self.poll(0x10)
        self.check('stretch.received', [0x55], slave.received)
        self.check('stretch.period', True, max(self.mon.periods, default=0) > 80)


@pyuvm.test()
class i2c_slave_write(I2cBase):
    async def body(self):
        master = I2cMasterBfm(self.dut, self.clk, period=80)
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('SADDR', 0x3a)
        await self.ral.write('CTRL', 3)
        await master.start()
        self.check('slave.addr.ack', True, await master.write_byte(0x74))
        self.check('slave.data.ack', True, await master.write_byte(0x5a))
        await master.stop()
        await self.cycles(20)
        self.check('slave.rx', 0x5a, await self.ral.read('SRXDATA'))
        self.check('slave.events', 0x60, (await self.ral.read('INT_STAT')) & 0x60)


@pyuvm.test()
class i2c_slave_read(I2cBase):
    async def body(self):
        master = I2cMasterBfm(self.dut, self.clk, period=80)
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('SADDR', 0x3a)
        await self.ral.write('CTRL', 3)
        await self.ral.write('STXDATA', 0xa6)
        await master.start()
        self.check('slave.addr.ack', True, await master.write_byte(0x75))
        self.check('slave.tx', 0xa6, await master.read_byte(False))
        await master.stop()
        async def supply():
            await self.poll(0x80)
            self.check("stxreq.active", 1, int(not self.dut.scl.value))
            await self.ral.write("STXDATA", 0x39)
        service = cocotb.start_soon(supply())
        await master.start()
        self.check("slave.addr.ack", True, await master.write_byte(0x75))
        self.check("slave.stretched.tx", 0x39, await master.read_byte(False))
        await service
        await master.stop()


class ArbitrationBase(I2cBase):
    dut_wins = False
    TIMEOUT_NS = 100_000_000

    async def body(self):
        await self.ral.write('CLKDIV', 7)
        cases = [(phase, bit) for phase in ('address', 'data') for bit in range(8)]
        self.rng.shuffle(cases)
        for phase, bit in cases:
            mask = 0x80 >> bit
            winner_address = (0xa4 & ~mask) if phase == 'address' else 0xa4
            winner_data = (0x52 & ~mask) if phase == 'data' else 0x52
            loser_address = winner_address | (mask if phase == 'address' else 0)
            loser_data = winner_data | (mask if phase == 'data' else 0)
            dut_address, dut_data = ((winner_address, winner_data) if self.dut_wins
                                     else (loser_address, loser_data))
            bfm_address, bfm_data = ((loser_address, loser_data) if self.dut_wins
                                     else (winner_address, winner_data))
            await self.ral.write('CTRL', 0)
            await self.ral.write('FIFO_CTRL', 1)
            await self.ral.write('INT_STAT', 0x1c)
            self.mon.events.clear()
            slave = I2cSlaveBfm(self.dut, self.clk, winner_address >> 1)
            slave_task = cocotb.start_soon(slave.run())
            other = I2cMasterBfm(self.dut, self.clk, second=True)
            competitor = cocotb.start_soon(other.compete(bfm_address, bfm_data))
            pulses = []
            async def watch_arbitration():
                active_cycles = 0
                while True:
                    await RisingEdge(self.clk)
                    await ReadOnly()
                    if ('start',) in self.mon.events and ('stop',) not in self.mon.events:
                        active_cycles += 1
                        # Allow the documented input filter to recognize START.
                        if active_cycles > 8 and not int(self.dut.bus_busy_state.value):
                            self.sb._err('BUSBUSY dropped before winning master STOP')
                    if int(self.dut.arb_lost_pulse.value):
                        pulses.append((other.position, int(self.dut.scl_oe.value),
                                       int(self.dut.sda_oe.value)))
            watcher = cocotb.start_soon(watch_arbitration())
            await self.ral.write('CMD', START | dut_address)
            await self.ral.write('CMD', STOP | dut_data)
            if not self.dut_wins:
                await self.ral.write('CMD', NOBYTE | STOP)
            await self.ral.write('CTRL', 1)
            if not self.dut_wins:
                await self.poll(8, limit=3000)
                self.halt_pins = (0, 0)
                status = await self.ral.read('STATUS')
                self.check('arb.busy.before.stop', 2, status & 2)
                self.check('arb.halted.queue', 2 if phase == 'address' else 1,
                           (status >> 12) & 15)
                await self.cycles(20)
                self.check('arb.sticky', 8, (await self.ral.read('INT_STAT')) & 8)
                self.check('arb.busy.while.halted', 2, (await self.ral.read('STATUS')) & 2)
            loss = await competitor
            if self.dut_wins:
                self.check('competitor.loss', (0 if phase == 'address' else 1, bit), loss)
                await FallingEdge(self.clk)
                self.check('competitor.released', (0, 0),
                           (int(self.dut.bfm2_scl_low.value), int(self.dut.bfm2_sda_low.value)))
                await self.poll(0x10, limit=3000)
                self.check('arb.dut.winner', 0, (await self.ral.read('INT_STAT')) & 8)
                self.check('arb.no.loss.pulse', [], pulses)
            else:
                self.check('competitor.winner', None, loss)
                self.check('dut.loss.bit', (0 if phase == 'address' else 1, bit), other.won_at)
                self.check('arb.loss.release.at.bit', [((0 if phase == 'address' else 1, bit), 0, 0)], pulses)
            await self.cycles(30)
            self.check('arb.winner.bytes', [('byte', winner_address, True), ('byte', winner_data, True)],
                       [e for e in self.mon.events if e[0] == 'byte'])
            self.check('arb.winner.stop', 1, self.mon.events.count(('stop',)))
            self.check('arb.busy.after.stop', 0, (await self.ral.read('STATUS')) & 2)
            if not self.dut_wins:
                self.check('arb.queue.still.halted', 2 if phase == 'address' else 1,
                           ((await self.ral.read('STATUS')) >> 12) & 15)
                await self.ral.write('FIFO_CTRL', 1)
                await self.ral.write('CMD', START | winner_address)
                await self.ral.write('CMD', STOP | winner_data)
                await self.cycles(30)
                self.check('arb.recovery.queued', 2, ((await self.ral.read('STATUS')) >> 12) & 15)
                self.check('arb.no.restart.while.halted', 1, self.mon.events.count(('start',)))
                self.halt_pins = None
                await self.ral.write('INT_STAT', 0x18)
                self.check('arb.clear', 0, (await self.ral.read('INT_STAT')) & 8)
                await self.poll(0x10, limit=3000)
                await self.cycles(20)
                self.check('arb.recovery.stop', 2, self.mon.events.count(('stop',)))
            self.arb_cov.sample(bit=bit, phase=phase, winner='dut' if self.dut_wins else 'bfm')
            slave_task.cancel()
            watcher.cancel()


@pyuvm.test()
class i2c_arbitration_lost(ArbitrationBase):
    pass


@pyuvm.test()
class i2c_arbitration_won(ArbitrationBase):
    dut_wins = True


@pyuvm.test()
class i2c_rand(I2cBase):
    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52)
        cocotb.start_soon(slave.run())
        await self.ral.write('CLKDIV', self.rng.randint(7, 15))
        await self.ral.write('CTRL', 1)
        expected = []
        for _ in range(5 * self.cfg['scale']):
            data = self.rng.randrange(256)
            expected.append(data)
            await self.ral.write('INT_STAT', 0x10)
            await self.ral.write('CMD', START | 0xa4)
            await self.ral.write('CMD', STOP | data)
            await self.poll(0x10)
            await self.cycles(20)
        self.check('random.bytes', expected, slave.received)


@pyuvm.test()
class i2c_rx_fifo_full(I2cBase):
    async def body(self):
        data = list(range(0x40, 0x48))
        cocotb.start_soon(I2cSlaveBfm(self.dut, self.clk, 0x52,
                                     read_data=data).run())
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        await self.ral.write('CMD', START | 0xa5)
        for i in range(8):
            await self.ral.write('CMD', READ | (NACK | STOP if i == 7 else 0))
        await self.poll(0x10, limit=4000)
        status = await self.ral.read('STATUS')
        self.check('rx.full.level', 8, (status >> 16) & 15)
        if ((status >> 16) & 15) == 8:
            self.beh.sample(event='rx_full')
        for value in data:
            self.check('rx.fifo.data', value, await self.ral.read('RXDATA'))


@pyuvm.test()
class i2c_slave_rx_fifo_full(I2cBase):
    async def body(self):
        master = I2cMasterBfm(self.dut, self.clk, period=80)
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('SADDR', 0x3a)
        await self.ral.write('CTRL', 3)
        await master.start()
        self.check('srx.address', True, await master.write_byte(0x74))
        for value in range(8):
            self.check('srx.ack', True, await master.write_byte(value))
        await master.stop()
        await self.cycles(20)
        status = await self.ral.read('STATUS')
        self.check('srx.full.level', 8, (status >> 24) & 15)
        if ((status >> 24) & 15) == 8:
            self.beh.sample(event='s_rx_full')
        for value in range(8):
            self.check('srx.fifo.data', value, await self.ral.read('SRXDATA'))


@pyuvm.test()
class i2c_receive_flush(I2cBase):
    async def body(self):
        cocotb.start_soon(I2cSlaveBfm(self.dut, self.clk, 0x52,
                                     read_data=[0xa5, 0x3c]).run())
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        for cmd in (START | 0xa5, READ, READ | NACK | STOP):
            await self.ral.write('CMD', cmd)
        await self.poll(0x10)
        self.check('rx.before.flush', 2, ((await self.ral.read('STATUS')) >> 16) & 15)
        await self.ral.write('FIFO_CTRL', 2)
        await self.cycles(3)
        self.check('rx.after.flush', 0, ((await self.ral.read('STATUS')) >> 16) & 15)
        self.check('rx.empty.read', 0, await self.ral.read('RXDATA'))
        self.check('rx.empty.interrupt', 0, (await self.ral.read('INT_STAT')) & 2)


@pyuvm.test()
class i2c_slave_unmatched_flush(I2cBase):
    async def body(self):
        master = I2cMasterBfm(self.dut, self.clk, period=80)
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('SADDR', 0x3a)
        await self.ral.write('CTRL', 3)
        await master.start()
        self.check('unmatched.address.nack', False, await master.write_byte(0x72))
        await master.stop()
        await self.cycles(20)
        self.check('unmatched.events', 0, (await self.ral.read('INT_STAT')) & 0x60)
        await master.start()
        self.check('matched.address.ack', True, await master.write_byte(0x74))
        self.check('matched.data.ack', True, await master.write_byte(0x42))
        await master.stop()
        await self.cycles(20)
        self.check('srx.before.flush', 1, ((await self.ral.read('STATUS')) >> 24) & 15)
        await self.ral.write('FIFO_CTRL', 8)
        await self.cycles(3)
        self.check('srx.after.flush', 0, ((await self.ral.read('STATUS')) >> 24) & 15)
        self.check('srx.empty.read', 0, await self.ral.read('SRXDATA'))
        self.check('srx.empty.interrupt', 0, (await self.ral.read('INT_STAT')) & 0x100)


@pyuvm.test()
class i2c_slave_rx_full_stretch(I2cBase):
    async def body(self):
        master = I2cMasterBfm(self.dut, self.clk, period=80)
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('SADDR', 0x3a)
        await self.ral.write('CTRL', 3)
        await master.start()
        self.check('stretch.rx.address', True, await master.write_byte(0x74))
        for value in range(8):
            self.check('stretch.rx.ack', True, await master.write_byte(value))

        async def free_slot():
            # The ninth byte is accepted only after the full FIFO is drained.
            for _ in range(3000):
                await FallingEdge(self.clk)
                if int(self.dut.scl_oe.value):
                    await self.cycles(100)
                    self.check('stretch.rx.held', 0, int(self.dut.scl.value))
                    self.check('stretch.rx.first', 0, await self.ral.read('SRXDATA'))
                    return
            self.sb._err('slave did not stretch on full RX FIFO')

        service = cocotb.start_soon(free_slot())
        self.check('stretch.rx.ninth.ack', True, await master.write_byte(8))
        await service
        await master.stop()
        await self.cycles(20)
        for value in range(1, 9):
            self.check('stretch.rx.order', value, await self.ral.read('SRXDATA'))


@pyuvm.test()
class i2c_nobyte_idle(I2cBase):
    async def body(self):
        await self.ral.write('CLKDIV', 7)
        await self.ral.write('CTRL', 1)
        await self.ral.write('CMD', NOBYTE)
        await self.cycles(100)
        self.check('nobyte.no.bus.activity', [], self.mon.events)
        self.check('nobyte.empty', 0, (await self.ral.read('STATUS') >> 12) & 15)
        await self.ral.write('CMD', START | NOBYTE)
        await self.cycles(100)
        await self.ral.write('CMD', STOP | NOBYTE)
        await self.poll(0x10)
        await self.cycles(20)
        self.check('nobyte.start.stop', [('start',), ('stop',)], self.mon.events)


@pyuvm.test()
class i2c_fsm_master_disable(I2cBase):
    """Disable from each observable master phase; include foreign bus wait."""
    def build_model(self):
        super().build_model()
        self.fsm = Covergroup('i2c.fsm_master_disable', 'Observed state at disable')
        self.states = {'S0': 1, 'S1': 2, 'S2': 3, 'S3': 4,
                       'B0': 5, 'B1': 6, 'B2': 7, 'B3': 8,
                       'P0': 10, 'P1': 11, 'WAITB': 13}
        self.fsm.point('state_event', {name + '_disable': name for name in self.states})

    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52)
        cocotb.start_soon(slave.run())
        await self.ral.write('CLKDIV', 127)
        order = list(self.states)
        self.rng.shuffle(order)
        for name in order:
            await self.ral.write('CTRL', 0)
            await self.ral.write('FIFO_CTRL', 15)
            await self.ral.write('INT_STAT', 0x7ff)
            await self.cycles(30)
            await self.ral.write('CTRL', 1)
            if name == 'WAITB':
                await FallingEdge(self.clk)
                self.dut.bfm2_sda_low.value = 1
                await self.cycles(30)
            await self.ral.write('CMD', START | STOP | (NOBYTE if name.startswith('P') else 0xa4))
            for _ in range(12000):
                await FallingEdge(self.clk)
                if int(self.dut.master_state.value) == self.states[name]:
                    break
            else:
                self.sb._err('master phase %s not reached' % name)
                continue
            # Another bus participant holds SCL low during the abort, so the
            # released SDA cannot create an unintended START/STOP edge.
            self.dut.bfm2_scl_low.value = 1
            observed = []
            async def watch():
                while True:
                    await RisingEdge(self.clk)
                    await ReadOnly()
                    observed.append(int(self.dut.master_state.value))
            task = cocotb.start_soon(watch())
            await self.ral.write('CTRL', 0)
            await self.cycles(5)
            task.cancel()
            self.check('disable.' + name, [self.states[name], 0],
                       [observed[-2] if 0 not in observed else observed[observed.index(0) - 1], 0 if 0 in observed else -1])
            if 0 in observed and observed.index(0) > 0 and observed[observed.index(0) - 1] == self.states[name]:
                self.fsm.sample(state_event=name)
            await FallingEdge(self.clk)
            self.dut.bfm2_sda_low.value = 0
            await self.cycles(20)
            self.dut.bfm2_scl_low.value = 0
            await self.cycles(30)


@pyuvm.test()
class i2c_fsm_sequences(I2cBase):
    """Exercise bus-busy wait, no-byte START/STOP and slave read ACK."""
    def build_model(self):
        super().build_model()
        self.fsm = Covergroup('i2c.fsm_sequences', 'Observed directed FSM transitions')
        self.targets = {'master_wait': ('master_state', 0, 13),
                        'master_resume': ('master_state', 13, 1),
                        'start_stop': ('master_state', 4, 10),
                        'slave_read_ack': ('slave_state', 5, 3)}
        self.fsm.point('transition', {name: name for name in self.targets})
        self.seen = set()

    async def watch_transitions(self):
        previous = {}
        while True:
            await RisingEdge(self.clk)
            await ReadOnly()
            for name, (signal, source, dest) in self.targets.items():
                now = int(getattr(self.dut, signal).value)
                if previous.get(signal) == source and now == dest:
                    self.seen.add(name)
                    self.fsm.sample(transition=name)
            previous = {signal: int(getattr(self.dut, signal).value)
                        for signal, _, _ in self.targets.values()}

    async def body(self):
        cocotb.start_soon(self.watch_transitions())
        await self.ral.write('CLKDIV', 15)
        await self.ral.write('CTRL', 1)
        foreign = I2cMasterBfm(self.dut, self.clk, period=80, second=True)
        await foreign.start()
        await self.cycles(20)
        await self.ral.write('CMD', START | STOP | NOBYTE)
        await self.cycles(30)
        self.check('foreign.wait', 13, int(self.dut.master_state.value))
        await foreign.stop()
        await self.poll(0x10, limit=2000)
        await self.cycles(30)
        await self.ral.write('CTRL', 0)
        await self.ral.write('FIFO_CTRL', 15)
        await self.ral.write('SADDR', 0x3a)
        await self.ral.write('STXDATA', 0x5a)
        await self.ral.write('STXDATA', 0xc3)
        await self.ral.write('CTRL', 3)
        master = I2cMasterBfm(self.dut, self.clk, period=100)
        await master.start()
        self.check('fsm.read.address', True, await master.write_byte(0x75))
        self.check('fsm.read.first', 0x5a, await master.read_byte(ack=True))
        self.check('fsm.read.second', 0xc3, await master.read_byte(ack=False))
        await master.stop()
        await self.cycles(30)
        for name in self.targets:
            self.check('fsm.transition.' + name, True, name in self.seen)


@pyuvm.test()
class i2c_fsm_slave_disable(I2cBase):
    """Interrupt addressed slave phases by clearing slave enable."""
    def build_model(self):
        super().build_model()
        self.states = {'AACK': 2, 'TXLD': 3, 'TX': 4,
                       'TACK': 5, 'RX': 6, 'RXPU': 7}
        self.fsm = Covergroup('i2c.fsm_slave_disable', 'Observed slave state at disable')
        self.fsm.point('state_event', {name + '_disable': name for name in self.states})

    async def body(self):
        await self.ral.write('CLKDIV', 15)
        await self.ral.write('SADDR', 0x3a)
        order = list(self.states)
        self.rng.shuffle(order)
        for name in order:
            await self.ral.write('CTRL', 0)
            await self.ral.write('FIFO_CTRL', 15)
            await self.ral.write('INT_STAT', 0x7ff)
            if name in ('TX', 'TACK'):
                await self.ral.write('STXDATA', 0xa5)
            await self.ral.write('CTRL', 3)
            # The idle prediction is only valid for master-only operation;
            # the addressed slave is permitted to drive the shared pins.
            self.idle_pins = False
            master = I2cMasterBfm(self.dut, self.clk, period=160)

            async def traffic():
                await master.start()
                await master.write_byte(0x75 if name in ('TXLD', 'TX', 'TACK') else 0x74)
                if name in ('TX', 'TACK'):
                    await master.read_byte(ack=False)
                elif name == 'RXPU':
                    for i in range(9):
                        await master.write_byte(i)
                else:
                    await master.write_byte(0x55)
            driver = cocotb.start_soon(traffic())
            for _ in range(30000):
                await FallingEdge(self.clk)
                if (int(self.dut.slave_state.value) == self.states[name] and
                        (name != 'RXPU' or int(self.dut.scl_oe.value))):
                    break
            else:
                self.sb._err('slave phase %s not reached' % name)
                driver.cancel()
                continue
            # Freeze the external clock in low, then disable the slave.
            self.dut.bfm_scl_low.value = 1
            driver.cancel()
            observed = []
            async def watch():
                while True:
                    await RisingEdge(self.clk)
                    await ReadOnly()
                    observed.append(int(self.dut.slave_state.value))
            watcher = cocotb.start_soon(watch())
            await self.ral.write('CTRL', 0)
            await self.cycles(5)
            watcher.cancel()
            actual = observed[observed.index(0) - 1] if 0 in observed and observed.index(0) else -1
            self.check('slave.disable.' + name, self.states[name], actual)
            if actual == self.states[name]:
                self.fsm.sample(state_event=name)
            await FallingEdge(self.clk)
            self.dut.bfm_sda_low.value = 0
            await self.cycles(20)
            self.dut.bfm_scl_low.value = 0
            await self.cycles(30)


@pyuvm.test()
class i2c_fsm_slave_restart(I2cBase):
    """Issue repeated START while the addressed slave is in RX, TX or TACK."""
    def build_model(self):
        super().build_model()
        self.targets = {'RX': 6, 'TX': 4, 'TACK': 5}
        self.fsm = Covergroup('i2c.fsm_slave_restart', 'Slave state at repeated START')
        self.fsm.point('state_event', {name + '_restart': name for name in self.targets})

    async def body(self):
        await self.ral.write('CLKDIV', 15)
        await self.ral.write('SADDR', 0x3a)
        order = list(self.targets)
        self.rng.shuffle(order)
        for name in order:
            await self.ral.write('CTRL', 0)
            await self.ral.write('FIFO_CTRL', 15)
            await self.ral.write('STXDATA', 0xff)
            await self.ral.write('CTRL', 3)
            self.idle_pins = False
            master = I2cMasterBfm(self.dut, self.clk, period=160)
            async def traffic():
                await master.start()
                await master.write_byte(0x74 if name == 'RX' else 0x75)
                if name != 'RX':
                    await master.read_byte(ack=False)
            driver = cocotb.start_soon(traffic())
            for _ in range(10000):
                await FallingEdge(self.clk)
                if (int(self.dut.slave_state.value) == self.targets[name] and
                        not int(self.dut.scl.value) and not int(self.dut.sda_oe.value)):
                    break
            else:
                self.sb._err('slave restart phase %s not reached' % name)
                driver.cancel()
                continue
            driver.cancel()
            observed = []
            async def watch():
                while True:
                    await RisingEdge(self.clk)
                    await ReadOnly()
                    observed.append(int(self.dut.slave_state.value))
            watcher = cocotb.start_soon(watch())
            await master.start()
            await self.cycles(20)
            watcher.cancel()
            pairs = list(zip(observed, observed[1:]))
            hit = (self.targets[name], 1) in pairs
            self.check('slave.restart.' + name, True, hit)
            if hit:
                self.fsm.sample(state_event=name)
            await master.stop()
            await self.cycles(30)


@pyuvm.test()
class i2c_fsm_master_phase_controls(I2cBase):
    """Reset or flush a queued command while each long master phase is active."""
    TIMEOUT_NS = 100_000_000

    def build_model(self):
        super().build_model()
        self.states = {'S0': 1, 'S1': 2, 'S2': 3, 'S3': 4,
                       'B0': 5, 'B1': 6, 'B2': 7, 'B3': 8,
                       'P0': 10, 'P1': 11, 'P2': 12, 'WAITB': 13}
        self.phase_cov = Covergroup('i2c.master_phase_controls',
                                    'Master state at reset or command FIFO flush')
        self.phase_cov.point('state', self.states)
        self.phase_cov.point('event', {'reset': 'reset', 'flush': 'flush'})
        self.phase_cov.cross('state_event', ['state', 'event'])

    async def body(self):
        cases = [(name, event) for name in self.states for event in ('reset', 'flush')]
        self.rng.shuffle(cases)
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52)
        cocotb.start_soon(slave.run())
        for name, event in cases:
            await self.ral.write('CTRL', 0)
            await self.ral.write('FIFO_CTRL', 15)
            await self.ral.write('INT_STAT', 0x1fc)
            await self.ral.write('CLKDIV', 127)
            await self.ral.write('CTRL', 1)
            foreign = I2cMasterBfm(self.dut, self.clk, second=True)
            if name == 'WAITB':
                await foreign.start()
                await self.cycles(20)
            cmd = START | STOP | (NOBYTE if name.startswith('P') else 0xa4)
            await self.ral.write('CMD', cmd)
            await self.ral.write('CMD', STOP | 0x57)
            for _ in range(12000):
                await FallingEdge(self.clk)
                if int(self.dut.master_state.value) == self.states[name]:
                    break
            else:
                self.sb._err('control phase %s not reached' % name)
                continue
            if event == 'reset':
                # Keep the bus low while reset releases the DUT's SDA driver.
                self.dut.bfm2_scl_low.value = 1
                self.ral.reset()
                self.disabled_fifos = {'CMD': 0, 'STXDATA': 0}
                self.fifo_valid = True
                self.idle_pins = False
                self.rstn.value = 0
                await self.cycles(5)
                self.check('phase.reset.' + name, (0, 0, 0),
                           (int(self.dut.master_state.value), int(self.dut.scl_oe.value),
                            int(self.dut.sda_oe.value)))
                self.phase_cov.sample(state=self.states[name], event=event)
                self.rstn.value = 1
                await self.cycles(10)
                self.dut.bfm2_sda_low.value = 0
                await self.cycles(10)
                self.dut.bfm2_scl_low.value = 0
                await self.cycles(20)
                self.check('phase.reset.queue.' + name, 0,
                           (await self.ral.read('STATUS') >> 12) & 15)
            else:
                # DIV is deliberately long enough for a qualified APB write
                # to complete inside the selected state, including random PCLKEN.
                await self.ral.write('FIFO_CTRL', 1)
                at_flush = int(self.dut.master_state.value)
                self.check('phase.flush.location.' + name, self.states[name], at_flush)
                if at_flush == self.states[name]:
                    self.phase_cov.sample(state=at_flush, event=event)
                if name == 'WAITB':
                    await foreign.stop()
                await self.poll(0x10, limit=8000)
                await self.cycles(20)
                self.check('phase.flush.queue.' + name, 0,
                           (await self.ral.read('STATUS') >> 12) & 15)
                self.check('phase.flush.no.queued.byte.' + name, False, 0x57 in slave.received)
            slave.received.clear()


@pyuvm.test()
class i2c_sclt(I2cBase):
    async def body(self):
        slave = I2cSlaveBfm(self.dut, self.clk, 0x52)
        cocotb.start_soon(slave.run())
        values = [0, self.rng.randint(1, 15), self.rng.randint(16, 80)]
        cases = [(low, high) for low in values for high in values]
        # Exercise counters beyond their low byte without making every cross
        # combination a long transfer.
        cases.append((self.rng.randint(256, 511), self.rng.randint(256, 511)))
        self.rng.shuffle(cases)
        for low, high in cases:
            await self.ral.write('CTRL', 0)
            await self.ral.write('CLKDIV', 7)
            await self.ral.write('SCLT', low | high << 16)
            await self.ral.write('INT_STAT', 0x1c)
            self.mon.widths.clear()
            await self.ral.write('CTRL', 1)
            await self.ral.write('CMD', START | 0xa4)
            await self.ral.write('CMD', STOP | 0x55)
            await self.poll(0x10, limit=15000)
            await self.cycles(20)
            lows = [width for kind, width, bit in self.mon.widths if kind == 'low']
            highs = [width for kind, width, bit in self.mon.widths if kind == 'high']
            self.check('sclt.samples', True, len(lows) >= 7 and len(highs) >= 7)
            timing = self.model.timing(7, low, high)
            for width in lows:
                self.check('sclt.low', timing['low'], width)
            for width in highs:
                self.check('sclt.high', timing['high_min'] + 8, width)
            self.timing_cov.sample(low=low, high=high)
            await self.ral.write('INT_STAT', 0x10)
            self.mon.timing_events.clear()
            for cmd in (START | NOBYTE, START | NOBYTE, STOP | NOBYTE,
                        START | STOP | NOBYTE):
                await self.ral.write('CMD', cmd)
            await self.poll(0x10, limit=3000)
            for _ in range(8 * (16 + low) + 1000):
                if len(self.mon.timing_events) >= 5:
                    break
                await self.cycles(1)
            events = self.mon.timing_events
            self.check('sclt.setup.events', ['start', 'start', 'stop', 'start', 'stop'],
                       [event[0] for event in events])
            if len(events) == 5:
                minimum = timing['setup']
                for index in (1, 2, 4):
                    _, when, rise = events[index]
                    self.check('sclt.setup.minimum', True,
                               rise is not None and when - rise >= minimum)
                self.check('sclt.bus_free.minimum', True,
                           events[3][1] - events[2][1] >= timing['bus_free'])

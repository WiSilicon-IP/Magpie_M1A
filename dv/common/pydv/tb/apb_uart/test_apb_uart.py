# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Specification-driven APB UART tests."""
import os
import cocotb
import pyuvm
from cocotb.triggers import FallingEdge, RisingEdge, ReadOnly
from magpie_dv import MagpieTest, Covergroup
from magpie_dv.agents.uart import UartTx, UartRx, UartFormat
from magpie_dv.apb import ApbItem


class UartModel:
    def __init__(self, test):
        self.t = test
        self.rx = []
        self.tx = []
        self.receiving = False
        self.changed = 0
        self.sticky = 0
        self.cycle = 0
        self.last_rx_activity = 0
        self.rx_started_at = 0
        self.rx_epoch = 0
        self.frame_epoch = None
        self.tx_busy_until = 0
        self.loop_start_at = 0
        self.timeout_fired = False

    def activity(self, window=4):
        self.changed = max(self.changed, window)

    def rx_start(self):
        self.frame_epoch = None
        if not (self.t.ral['CTRL'].mirror & 2):
            return
        self.frame_epoch = self.rx_epoch
        self.receiving = True
        self.rx_started_at = self.cycle
        self.last_rx_activity = self.cycle
        self.timeout_fired = False

    def rx_glitch(self):
        if self.t.ral['CTRL'].mirror & 2:
            self.rx_start()
            cocotb.start_soon(self._finish_glitch(self.rx_epoch))

    async def _finish_glitch(self, epoch):
        # The receiver rejects a short start at the middle-bit sample.  Allow
        # the synchronizer and oversampling phase around that transition.
        self.activity(self.t.tx.fmt.div + 6)
        await self.t.cycles(self.t.tx.fmt.period // 2 + self.t.tx.fmt.div + 4)
        if epoch == self.rx_epoch:
            self.receiving = False
            self.last_rx_activity = self.cycle
            self.activity(self.t.tx.fmt.div + 6)

    def rx_complete(self, data, perr, ferr):
        if self.frame_epoch is not None:
            cocotb.start_soon(self._complete_later(data, perr, ferr, self.frame_epoch))
        self.frame_epoch = None

    async def _complete_later(self, data, perr, ferr, epoch):
        # Two synchronizer clocks plus up to one 16x sample tick and FIFO
        # pipeline. The checker masks the adjacent transition window.
        self.activity(self.t.tx.fmt.div + 6)
        await self.t.cycles(self.t.tx.fmt.div + 4)
        self.receiving = False
        if epoch != self.rx_epoch or not (self.t.ral['CTRL'].mirror & 2):
            return
        value = data | (int(perr) << 9) | (int(ferr) << 8)
        self.sticky |= (int(perr) << 4) | (int(ferr) << 5)
        if len(self.rx) == 16:
            self.sticky |= 8
        else:
            self.rx.append(value)
            self.t.sb.expect('uart.rx', value)
        self.last_rx_activity = self.cycle
        self.timeout_fired = False
        self.activity()

    def tx_start(self, loop=False):
        if not self.tx:
            self.t.sb._err('TX start with empty model FIFO')
            return
        data = self.tx.pop(0)
        ctrl = self.t.ral['CTRL'].mirror
        bits = 5 + ((ctrl >> 2) & 3)
        stops = 2 if ctrl & 0x40 else 1
        data &= (1 << bits) - 1
        if not loop:
            self.t.sb.expect('uart.tx', (data, False, (1,) * stops))
        else:
            cocotb.start_soon(self._loop_receive(data, bits, bool(ctrl & 0x10)))
        self.tx_busy_until = self.cycle + self.t.rx.fmt.period * (1 + bits + bool(ctrl & 0x10) + stops)
        self.activity(self.t.rx.fmt.div + 5)

    async def _loop_receive(self, data, bits, parity):
        self.rx_start()
        await self.t.cycles(self.t.rx.fmt.period * (1 + bits + parity) + self.t.rx.fmt.period // 2)
        self.rx_complete(data, False, False)

    def flags(self):
        thresholds = self.t.ral['FIFOCTRL'].mirror
        return self.sticky | int(len(self.tx) <= (thresholds & 15)) | (int(len(self.rx) > ((thresholds >> 8) & 15)) << 1)

    def tx_boundary(self):
        margin = self.t.rx.fmt.div + 6
        return bool(self.tx and self.t.ral['CTRL'].mirror & 1 and
                    self.cycle >= self.tx_busy_until - margin and
                    self.cycle <= self.tx_busy_until + margin)

    def on_tx(self, reg, it):
        self.activity(self.t.rx.fmt.div + 6)
        if it.strb & 1:
            data = it.data & 255
            if len(self.tx) < 16:
                self.tx.append(data)
            else:
                self.sticky |= 0x40

    def on_ctrl(self, reg, it):
        self.activity(self.t.rx.fmt.div + 6)
        if not reg.mirror & 2:
            self.rx_epoch += 1
            self.receiving = False

    def on_fifoctrl(self, reg, it):
        self.activity()
        if it.strb & 4 and it.data & (1 << 16):
            self.tx.clear()
        if it.strb & 4 and it.data & (1 << 17):
            self.rx.clear()
            self.t.sb.flush('uart.rx')

    def on_is(self, reg, it):
        if it.strb & 1:
            self.sticky &= ~(it.data & 0x7c)
        self.activity()

    def rx_read(self, reg, it):
        self.activity()
        self.last_rx_activity = self.cycle
        self.timeout_fired = False
        expected = self.rx.pop(0) if self.rx else 0x80000000
        if expected != 0x80000000:
            self.t.sb.observe('uart.rx', it.rdata & 0x3ff)
        return expected, 0x800003ff


class UartBase(MagpieTest):
    SPEC = 'ip/periph/apb_uart/regs/apb_uart.yaml'

    def build_model(self):
        self.model = UartModel(self)
        self.tx = UartTx(self.dut.uart_rx_i, self.clk,
                         start_callback=self.model.rx_start,
                         receive_callback=self.model.rx_complete,
                         glitch_callback=self.model.rx_glitch)
        self.rx = UartRx(self.dut.uart_tx_o, self.clk, self._frame,
                         error_callback=self.sb._err, start_callback=self.model.tx_start)
        self.state_cov = Covergroup('uart.format_rx_irq', 'Format, receive occupancy, and interrupt cause')
        self.state_cov.point('bits', {str(i): i for i in range(5, 9)})
        self.state_cov.point('parity', {p: p for p in ('none', 'even', 'odd')})
        self.state_cov.point('level', {'empty': 0, 'low': (1, 7), 'high': (8, 15), 'full': 16})
        self.state_cov.point('cause', {s: s for s in ('txthr', 'rxthr', 'rxto', 'rxovr', 'perr', 'ferr', 'txovr')})
        self.state_cov.cross('format_level_cause', ['bits', 'parity', 'level', 'cause'],
                             ignore=lambda b: b[2] == 'empty' and b[3] == 'rxthr')
        self.cg = Covergroup('uart.format', 'Serial format and direction')
        self.cg.point('bits', {str(i): i for i in range(5, 9)})
        self.cg.point('parity', {p: p for p in ('none', 'even', 'odd')})
        self.cg.point('stop', {'one': 1, 'two': 2})
        self.cg.point('direction', {'tx': 'tx', 'rx': 'rx'})
        self.cg.cross('format_direction', ['bits', 'parity', 'stop', 'direction'])
        self.irq_cross = Covergroup('uart.threshold_cross', 'TX threshold and FIFO occupancy')
        self.irq_cross.point('threshold', {'zero': 0, 'maximum': 15})
        self.irq_cross.point('level', {'empty': 0, 'partial': (1, 15), 'full': 16})
        self.irq_cross.point('irq', {'asserted': 1, 'deasserted': 0})
        self.irq_cross.cross('threshold_level_irq', ['threshold', 'level', 'irq'],
            ignore=lambda b: (b[0] == 'zero' and ((b[1] == 'empty') != (b[2] == 'asserted')))
                          or (b[0] == 'maximum' and ((b[1] != 'full') != (b[2] == 'asserted'))))
        self.events = Covergroup('uart.events', 'FIFO, interrupts, serial errors and baud')
        self.boundaries = Covergroup('uart.boundaries', 'Serial divider and second stop behaviour')
        self.boundaries.point('divider', {'minimum': 1, 'small': (2, 7), 'large': (8, 65535)})
        self.boundaries.point('second_stop', {'high': 'high', 'low': 'low'})
        self.levels = Covergroup('uart.levels', 'Observed FIFO levels and interrupt sources')
        for name in ('txlevel', 'rxlevel'):
            self.levels.point(name, {'empty': 0, 'partial': (1, 15), 'full': 16})
        self.levels.point('source', {x: x for x in ('txthr', 'rxthr', 'rxto', 'rxovr', 'perr', 'ferr', 'txovr')})
        self.mask_cov = Covergroup('uart.interrupt_mask', 'Sticky interrupt source and masking')
        self.mask_cov.point('source', {x: x for x in ('rxto', 'rxovr', 'perr', 'ferr', 'txovr')})
        self.mask_cov.point('enable', {'masked': 0, 'enabled': 1})
        self.mask_cov.cross('source_enable', ['source', 'enable'])
        self.events.point('event', {x: x for x in ('empty', 'txfull', 'txover', 'rxfull', 'rxover',
            'txflush', 'rxflush', 'perr', 'ferr', 'break', 'glitch', 'timeout', 'loop', 'irq',
            'skew_minus', 'skew_plus', 'div_min', 'div_large')})

    def connect_model(self):
        self.ral.write_hooks['TXDATA'] = self.model.on_tx
        self.ral.write_hooks['CTRL'] = self.model.on_ctrl
        self.ral.write_hooks['FIFOCTRL'] = self.model.on_fifoctrl
        self.ral.write_hooks['IS'] = self.model.on_is
        self.ral.write_hooks['IE'] = lambda reg, it: self.model.activity()
        self.ral.read_hooks['RXDATA'] = self.model.rx_read
        self.ral.read_hooks['STATUS'] = self._status_read
        self.ral.read_hooks['IS'] = self._is_read

    def _status_read(self, reg, it):
        self.levels.sample(txlevel=(it.rdata >> 8) & 31, rxlevel=(it.rdata >> 16) & 31)
        rx, tx = len(self.model.rx), len(self.model.tx)
        expected = (rx << 16) | (tx << 8) | (int(rx == 0) << 3) | (int(rx == 16) << 2) | (int(tx == 0) << 1) | int(tx == 16)
        expected |= int(bool(tx) or self.model.cycle < self.model.tx_busy_until) << 4
        expected |= int(self.model.receiving) << 5
        mask = 0x1f1f3f if not self.model.changed else 0
        # TX can leave the FIFO just before the externally visible start.
        if self.model.tx_boundary():
            mask &= ~0x1f13
        if self.model.receiving and self.model.cycle - self.model.rx_started_at <= self.tx.fmt.div + 5:
            mask &= ~0x20
        if abs(self.model.cycle - self.model.tx_busy_until) <= self.rx.fmt.div + 6:
            mask &= ~0x10
        return expected, mask

    def _is_read(self, reg, it):
        for bit, name in enumerate(('txthr', 'rxthr', 'rxto', 'rxovr', 'perr', 'ferr', 'txovr')):
            if it.rdata & (1 << bit):
                self.levels.sample(source=name)
        expected, mask = self.model.flags(), 0x7f if not self.model.changed else 0
        if self.model.tx_boundary():
            mask &= ~1
        period = self.tx.fmt.period
        if self.model.rx and abs(self.model.cycle - self.model.last_rx_activity - 32 * period) <= period:
            mask &= ~4
        return expected, mask

    def drive_defaults(self):
        self.dut.uart_rx_i.value = 1

    async def post_reset(self):
        cocotb.start_soon(self.rx.run())
        cocotb.start_soon(self._check_pins())

    async def _check_pins(self):
        previous_loop = False
        last_coverage = None
        loop_error = False
        masked_irq_cycles = 0
        disabled_cycles = 0
        idle_error = irq_error = threshold_error = ready_error = False
        while True:
            await RisingEdge(self.clk)
            await ReadOnly()
            self.model.cycle += 1
            m = self.model
            ctrl = self.ral['CTRL'].mirror
            period = self.tx.fmt.period
            if m.rx and not m.receiving and not m.timeout_fired and m.cycle - m.last_rx_activity >= 32 * period:
                m.sticky |= 4
                m.timeout_fired = True
            if ctrl & 0x81 == 0x81 and m.tx and m.cycle >= m.tx_busy_until and not m.loop_start_at:
                m.loop_start_at = m.cycle + self.tx.fmt.div + 3
            if m.loop_start_at and m.cycle >= m.loop_start_at:
                m.loop_start_at = 0
                if m.tx and ctrl & 0x81 == 0x81:
                    m.tx_start(loop=True)
            flags = m.flags()
            bits = 5 + ((ctrl >> 2) & 3)
            parity = 'none' if not ctrl & 0x10 else ('odd' if ctrl & 0x20 else 'even')
            coverage_state = (bits, parity, len(m.rx), flags)
            if coverage_state != last_coverage:
                for bit, cause in enumerate(('txthr', 'rxthr', 'rxto', 'rxovr', 'perr', 'ferr', 'txovr')):
                    if flags & (1 << bit):
                        self.state_cov.sample(bits=bits, parity=parity, level=len(m.rx), cause=cause)
                last_coverage = coverage_state
            timeout_window = m.rx and abs(m.cycle - m.last_rx_activity - 32 * period) <= period
            if not m.changed and not timeout_window and not m.tx_boundary():
                mismatch = int(self.dut.irq_o.value) != bool(flags & self.ral['IE'].mirror & 0x7f)
                if mismatch and not threshold_error:
                    self.sb._err('IRQ differs from FIFO and interrupt model')
                threshold_error = mismatch
            else:
                threshold_error = False
            mismatch = int(self.dut.pready.value) != 1
            if mismatch and not ready_error:
                self.sb._err('PREADY is not asserted')
            ready_error = mismatch
            if self.model.changed:
                self.model.changed -= 1
            ie = self.ral['IE'].mirror & 0x7f
            loop = bool(self.ral['CTRL'].mirror & 0x80)
            if loop and previous_loop:
                expected = 0 if os.environ.get('UART_INJECT_CHECKER_FAULT') == '1' else 1
                mismatch = int(self.dut.uart_tx_o.value) != expected
                if mismatch and not loop_error:
                    self.sb._err('LOOP TX output disagrees with model')
                loop_error = mismatch
            else:
                loop_error = False
            previous_loop = loop
            # The RAL mirror advances at the APB sample edge; allow the
            # completing edge and a full bit time for a transmitter already
            # active when software disables it.
            disabled_cycles = disabled_cycles + 1 if not (self.ral['CTRL'].mirror & 1) else 0
            if disabled_cycles > self.rx.fmt.period * 14 and not loop:
                mismatch = int(self.dut.uart_tx_o.value) != 1
                if mismatch and not idle_error:
                    self.sb._err('TX line not idle after transmitter disabled')
                idle_error = mismatch
            else:
                idle_error = False
            masked_irq_cycles = masked_irq_cycles + 1 if not self.ral['IE'].mirror else 0
            if masked_irq_cycles > 2:
                mismatch = int(self.dut.irq_o.value) != 0
                if mismatch and not irq_error:
                    self.sb._err('IRQ asserted with all interrupt enables clear')
                irq_error = mismatch
            else:
                irq_error = False

    def _frame(self, frame):
        self.sb.observe('uart.tx', (frame.data, frame.parity_error, frame.stops))
        self.check(not frame.bit_period or frame.bit_period % self.rx.fmt.period == 0,
                   'TX transition timing differs from configured bit period')

    def check(self, condition, msg):
        if not condition:
            self.sb._err(msg)

    async def configure(self, bits=8, parity='none', stops=1, div=1, enable=3, loop=False):
        self.tx.fmt = self.rx.fmt = UartFormat(div, bits, parity, stops)
        ctrl = ((bits - 5) << 2) | (0 if parity == 'none' else 0x10) | (0x20 if parity == 'odd' else 0) | (0x40 if stops == 2 else 0) | enable | (0x80 if loop else 0)
        await self.ral.write('CTRL', 0)
        await self.ral.write('BAUD', div)
        self.boundaries.sample(divider=div)
        await self.ral.write('CTRL', ctrl)
        await self.cycles(max(64, 8 * (div + 1)))

    async def send_tx(self, data):
        await self.ral.write('TXDATA', data)

    async def send_rx(self, data, perr=False, ferr=False, skew=0):
        fmt = self.tx.fmt
        await self.tx.send(data, perr, ferr, skew)
        await self.cycles(8 * (fmt.div + 1))

    async def read_rx(self):
        return await self.ral.read('RXDATA')

    def format_hit(self, direction):
        f = self.tx.fmt
        self.cg.sample(bits=f.bits, parity=f.parity, stop=f.stops, direction=direction)

    async def wait_frame(self):
        f = self.rx.fmt
        await self.cycles(f.period * (f.bits + f.stops + 4))

    async def drain(self):
        await self.cycles(10)


@pyuvm.test()
class uart_regs(UartBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=('CTRL', 'BAUD'))
        await self.reg_strobe_check(exclude=('CTRL', 'BAUD'))
        await self.unmapped_check(16)
        self.events.sample(event='empty')


@pyuvm.test()
class uart_tx_formats(UartBase):
    async def body(self):
        for bits in range(5, 9):
            for parity in ('none', 'even', 'odd'):
                for stops in (1, 2):
                    await self.configure(bits, parity, stops)
                    await self.send_tx(self.rng.randrange(256))
                    await self.wait_frame()
                    self.format_hit('tx')


@pyuvm.test()
class uart_rx_formats(UartBase):
    async def body(self):
        for bits in range(5, 9):
            for parity in ('none', 'even', 'odd'):
                for stops in (1, 2):
                    await self.configure(bits, parity, stops)
                    await self.send_rx(self.rng.randrange(256))
                    await self.read_rx()
                    self.format_hit('rx')


@pyuvm.test()
class uart_errors(UartBase):
    async def body(self):
        await self.configure(parity='even')
        await self.send_rx(0x59, perr=True)
        await self.read_rx()
        self.events.sample(event='perr')
        await self.send_rx(0x23, ferr=True)
        await self.read_rx()
        self.events.sample(event='ferr')
        status = await self.ral.read('IS')
        self.check(status & 0x30 == 0x30, 'PERR/FERR sticky flags')
        await self.ral.write('IS', 0x30)
        await self.tx.glitch()
        await self.read_rx()
        self.events.sample(event='glitch')
        await self.tx.send_break()
        await self.read_rx()
        await self.read_rx()
        self.events.sample(event='break')


@pyuvm.test()
class uart_fifo_irq(UartBase):
    async def body(self):
        await self.configure(enable=0)
        await self.ral.write('IE', 0x41)
        for i in range(17):
            await self.ral.write('TXDATA', i)
        await self.cycles(4)
        s = await self.ral.read('STATUS')
        self.check((s >> 8 & 31) == 16 and s & 1, 'TX FIFO full')
        self.check((await self.ral.read('IS')) & 0x40, 'TX overflow flag')
        self.check(int(self.dut.irq_o.value) == 1, 'TX overflow interrupt')
        for event in ('txfull', 'txover', 'irq'):
            self.events.sample(event=event)
        await self.ral.write('FIFOCTRL', 1 << 16)
        await self.cycles(4)
        self.check((await self.ral.read('STATUS')) & 2, 'TX flush')
        self.events.sample(event='txflush')
        await self.ral.write('CTRL', 0x0e)
        await self.cycles(20)
        for i in range(16):
            await self.send_rx(i)
        # The seventeenth received frame must be dropped.
        await self.tx.send(0x7f)
        await self.cycles(20)
        s = await self.ral.read('STATUS')
        self.check((s >> 16 & 31) == 16 and s & 4, 'RX FIFO full')
        self.check((await self.ral.read('IS')) & 8, 'RX overflow flag')
        self.events.sample(event='rxfull')
        self.events.sample(event='rxover')
        for _ in range(16):
            await self.read_rx()
        await self.send_rx(0x72)
        await self.ral.write('FIFOCTRL', 1 << 17)
        await self.cycles(4)
        await self.read_rx()
        self.events.sample(event='rxflush')


@pyuvm.test()
class uart_rx_timeout(UartBase):
    async def body(self):
        await self.configure()
        await self.send_rx(0xa6)
        await self.cycles(self.tx.fmt.period * 34)
        self.check((await self.ral.read('IS')) & 4, 'RX timeout flag')
        await self.read_rx()
        await self.ral.write('IS', 4)
        self.check(not ((await self.ral.read('IS')) & 4), 'RX timeout clear')
        self.events.sample(event='timeout')


@pyuvm.test()
class uart_loopback(UartBase):
    async def body(self):
        await self.configure(loop=True)
        await self.ral.write('TXDATA', 0x69)
        await self.wait_frame()
        self.check(int(self.dut.uart_tx_o.value) == 1, 'loop output must remain high')
        await self.read_rx()
        self.events.sample(event='loop')


@pyuvm.test()
class uart_loopback_queued(UartBase):
    """Consecutive internal frames preserve FIFO order across both queues."""
    async def body(self):
        await self.configure(loop=True, parity='odd', stops=2, enable=2)
        values = [self.rng.randrange(256) for _ in range(6)]
        for value in values:
            await self.send_tx(value)
        await self.ral.write('IE', 3)
        await self.ral.write('CTRL', 0xff)
        for _ in values:
            await self.wait_frame()
            await self.ral.read('STATUS')
            await self.ral.read('IS')
        for _ in values:
            await self.read_rx()
        await self.read_rx()


@pyuvm.test()
class uart_baud(UartBase):
    async def body(self):
        for div, skew, event in ((1, -.02, 'skew_minus'), (1, .02, 'skew_plus'), (16, 0, 'div_large')):
            await self.configure(div=div)
            await self.send_rx(0xa5, skew=skew)
            await self.read_rx()
            self.events.sample(event=event)
            if div == 1:
                self.events.sample(event='div_min')


@pyuvm.test()
class uart_second_stop(UartBase):
    """RX checks the first stop only, including a malformed second stop."""
    async def body(self):
        await self.configure(stops=2)
        await self.send_rx(0x39)
        await self.read_rx()
        self.boundaries.sample(second_stop='high')
        await self.tx.send(0xa6, second_stop_error=True)
        await self.cycles(16)
        await self.read_rx()
        self.check(not ((await self.ral.read('IS')) & 0x20),
                   'second stop must not set FERR')
        self.boundaries.sample(second_stop='low')


@pyuvm.test()
class uart_rand(UartBase):
    """Seeded full-duplex data under independently generated serial traffic."""
    async def body(self):
        await self.configure(div=2, parity='odd', stops=2)
        for _ in range(12 * self.cfg['scale']):
            outgoing = self.rng.randrange(256)
            incoming = self.rng.randrange(256)
            sender = cocotb.start_soon(self.send_rx(incoming))
            await self.send_tx(outgoing)
            await sender
            await self.wait_frame()
            await self.read_rx()


@pyuvm.test()
class uart_thresholds(UartBase):
    async def body(self):
        await self.configure()
        await self.ral.write('FIFOCTRL', 0x0201)
        await self.ral.write('IE', 3)
        status = await self.ral.read('IS')
        self.check(status & 3 == 1, 'empty TX threshold')
        self.check(int(self.dut.irq_o.value) == 1, 'TX threshold IRQ')
        await self.ral.write('IE', 2)
        self.check(int(self.dut.irq_o.value) == 0, 'IRQ masks TX threshold')
        for i in range(3):
            await self.send_rx(i + 1)
            await self.ral.read('STATUS')
            status = await self.ral.read('IS')
            self.check(bool(status & 2) == (i == 2), 'RX threshold crossing')
        self.check(int(self.dut.irq_o.value) == 1, 'RX threshold IRQ')
        await self.read_rx()
        self.check(not ((await self.ral.read('IS')) & 2), 'RX threshold deassertion')
        self.check(int(self.dut.irq_o.value) == 0, 'RX IRQ deassertion')
        await self.read_rx()
        await self.read_rx()


@pyuvm.test()
class uart_timeout_restart(UartBase):
    async def body(self):
        await self.configure()
        period = self.tx.fmt.period
        await self.send_rx(0x12)
        await self.cycles(period * 16)
        await self.send_rx(0x34)
        await self.cycles(period * 16)
        self.check(not ((await self.ral.read('IS')) & 4), 'new character must restart timeout')
        await self.read_rx()
        await self.cycles(period * 20)
        self.check(not ((await self.ral.read('IS')) & 4), 'read must restart timeout')
        await self.cycles(period * 14)
        self.check((await self.ral.read('IS')) & 4, 'timeout after 32 idle bits')
        await self.read_rx()


@pyuvm.test()
class uart_tx_hold(UartBase):
    async def body(self):
        await self.configure(enable=0)
        for value in (0x55, 0xa3, 0x69):
            await self.ral.write('TXDATA', value)
        await self.cycles(self.tx.fmt.period * 3)
        status = await self.ral.read('STATUS')
        self.check((status >> 8 & 31) == 3, 'TXEN=0 must retain queued data')
        self.check(int(self.dut.uart_tx_o.value) == 1, 'TXEN=0 must keep line idle')
        await self.ral.write('CTRL', 0x0d)
        await self.cycles(self.tx.fmt.period * 40)
        self.check((await self.ral.read('STATUS')) & 2, 'TX queue drains after enable')


@pyuvm.test()
class uart_threshold_boundaries(UartBase):
    """Sweep all TX threshold values against every FIFO occupancy."""
    async def body(self):
        await self.configure(enable=0)
        await self.ral.write('IE', 1)
        for threshold in range(16):
            await self.ral.write('FIFOCTRL', (1 << 16) | threshold)
            await self.cycles(5)
            for level in range(17):
                if level:
                    await self.ral.write('TXDATA', self.rng.randrange(256))
                    await self.cycles(4)
                status = await self.ral.read('STATUS')
                flags = await self.ral.read('IS')
                expected = int(level <= threshold)
                self.check((status >> 8 & 31) == level, 'TX occupancy in threshold sweep')
                self.check((flags & 1) == expected, 'TX threshold in threshold sweep')
                self.check(int(self.dut.irq_o.value) == expected, 'TX IRQ in threshold sweep')
                self.irq_cross.sample(threshold=threshold, level=(status >> 8) & 31,
                                      irq=int(self.dut.irq_o.value))
        await self.ral.write('FIFOCTRL', 1 << 16)
        await self.cycles(5)


@pyuvm.test()
class uart_rx_disable(UartBase):
    """Disabling RX during a frame discards the partial character."""
    async def body(self):
        await self.configure()
        sender = cocotb.start_soon(self.tx.send(0x55))
        await self.cycles(self.tx.fmt.period * 2)
        await self.ral.write('CTRL', 0x0d)
        await sender
        await self.cycles(self.tx.fmt.period * 2)
        await self.read_rx()
        self.check((await self.ral.read('STATUS')) & 8, 'disabled RX must discard frame')
        await self.ral.write('CTRL', 0x0f)
        await self.cycles(self.tx.fmt.period * 2)
        await self.send_rx(0xa6)
        await self.read_rx()

        # Re-enable while the original frame is still on the wire. All data
        # bits are high so no second falling edge can start another frame.
        sender = cocotb.start_soon(self.tx.send(0xff))
        await self.cycles(self.tx.fmt.period * 2)
        await self.ral.write('CTRL', 0x0d)
        await self.cycles(self.tx.fmt.period)
        await self.ral.write('CTRL', 0x0f)
        await sender
        await self.read_rx()


@pyuvm.test()
class uart_flush_active(UartBase):
    """TX disable and FIFO flush do not truncate the active frame."""
    async def body(self):
        await self.configure()
        await self.send_tx(0x55)
        await self.cycles(self.tx.fmt.period * 2)
        await self.ral.write('CTRL', 0x0e)
        await self.ral.write('TXDATA', 0xa5)
        await self.ral.write('FIFOCTRL', 1 << 16)
        await self.cycles(5)
        status = await self.ral.read('STATUS')
        self.check(bool(status & 0x10), 'active transmitter must remain busy after flush')
        self.check(bool(status & 2), 'flush must discard the disabled TX queue')
        await self.wait_frame()
        self.check(not ((await self.ral.read('STATUS')) & 0x10), 'active frame must finish')


@pyuvm.test()
class uart_coverage_followup(UartBase):
    """Exercise reachable transitions identified in the Verilator report."""
    async def body(self):
        # PPROT is documented as ignored.  The adapter supports raw accesses.
        for prot in range(8):
            it = await self.ral.access.transfer(ApbItem(addr=0xffc, write=False, prot=prot))
            self.check(it.rdata == 0x55410100, 'IPID must ignore PPROT')
        # The high divider bits can be tested without waiting for a frame.
        for div in (0xffff, 1):
            await self.ral.write('BAUD', div)
            self.check((await self.ral.read('BAUD')) & 0xffff == div, 'BAUD readback')
        # A divider write does not reload an already running counter.
        await self.cycles(65536)
        await self.configure(parity='even')
        # Wrap the RX FIFO write pointer and overwrite every slot with a
        # complementary pattern and both per-character error flag values.
        for data, perr, ferr in ((0xff, True, True), (0, False, False)):
            for _ in range(16):
                await self.send_rx(data, perr=perr, ferr=ferr)
            for _ in range(16):
                await self.read_rx()
        await self.ral.write('IS', 0x30)
        self.check((await self.ral.read('IS')) & 0x30 == 0, 'clear error interrupts')
        await self.ral.write('CTRL', 0x8f)
        await self.cycles(4)
        await self.ral.write('CTRL', 0x0f)
        await self.cycles(4)


@pyuvm.test()
class uart_sticky_masks(UartBase):
    """Check each sticky source, its mask, and independent W1C clearing."""
    async def exercise(self, bit, name):
        self.check(bool((await self.ral.read('IS')) & bit), name + ' must latch')
        for enabled in (0, 1):
            await self.ral.write('IE', bit if enabled else 0)
            await self.cycles(5)
            self.check(int(self.dut.irq_o.value) == enabled, name + ' IRQ mask')
            self.mask_cov.sample(source=name, enable=enabled)
        await self.ral.write('IS', bit)
        await self.cycles(5)
        self.check(not ((await self.ral.read('IS')) & bit), name + ' W1C')
        self.check(int(self.dut.irq_o.value) == 0, name + ' IRQ after W1C')
        await self.ral.write('IE', 0)

    async def body(self):
        await self.configure(parity='even', enable=0)
        for i in range(17):
            await self.send_tx(i)
        await self.cycles(5)
        await self.exercise(0x40, 'txovr')
        await self.ral.write('FIFOCTRL', 1 << 16)
        await self.ral.write('CTRL', 0x1e)
        await self.cycles(64)
        await self.send_rx(0x55, perr=True)
        await self.exercise(0x10, 'perr')
        await self.read_rx()
        await self.send_rx(0xa5, ferr=True)
        await self.exercise(0x20, 'ferr')
        await self.read_rx()
        for i in range(16):
            await self.send_rx(i)
        await self.tx.send(0x7f)
        await self.cycles(20)
        await self.exercise(8, 'rxovr')
        for _ in range(16):
            await self.read_rx()
        await self.send_rx(0x42)
        await self.cycles(self.tx.fmt.period * 34)
        await self.exercise(4, 'rxto')
        await self.read_rx()


@pyuvm.test()
class uart_format_level_interrupts(UartBase):
    """Keep independently induced sticky causes while sweeping formats and RX levels."""
    async def body(self):
        await self.configure(parity='even', enable=0)
        for i in range(17):
            await self.send_tx(i)
        await self.ral.write('FIFOCTRL', 1 << 16)
        await self.configure(parity='even')
        await self.send_rx(0x55, perr=True, ferr=True)
        await self.cycles(self.tx.fmt.period * 34)
        for i in range(16):
            await self.send_rx(i)
        await self.ral.write('FIFOCTRL', 1 << 17)
        await self.cycles(8)
        await self.ral.write('IE', 0x7f)
        for bits in range(5, 9):
            for parity in ('none', 'even', 'odd'):
                await self.configure(bits=bits, parity=parity)
                await self.ral.read('IS')
                for i in range(16):
                    await self.send_rx(i)
                await self.ral.read('STATUS')
                await self.ral.read('IS')
                for _ in range(16):
                    await self.read_rx()
                await self.cycles(8)

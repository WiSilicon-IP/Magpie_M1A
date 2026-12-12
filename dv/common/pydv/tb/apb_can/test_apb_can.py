# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""CAN APB and frame-level checks derived from the register specification."""
import cocotb
import pyuvm
import os
from cocotb.triggers import RisingEdge, ReadOnly
from magpie_dv import Covergroup, MagpieTest
from magpie_dv.agents.can import CanFrame, CanNode

BTR = 0x001c0002


class CanModel:
    """Acceptance and four-entry FIFO model, independent of the DUT."""
    def __init__(self):
        self.fifo = []
        self.filters = [(0, 0), (0, 0)]
        self.enabled = 0
        self.overflow = False

    def accepts(self, frame):
        value = frame.identifier | (int(frame.extended) << 29)
        return not self.enabled or any(
            self.enabled & (1 << n) and ((value ^ ident) & mask) == 0
            for n, (ident, mask) in enumerate(self.filters))

    def receive(self, frame):
        if not self.accepts(frame):
            return False
        if len(self.fifo) == 4:
            self.overflow = True
            return False
        self.fifo.append(frame)
        return True


class CanBase(MagpieTest):
    SPEC = "ip/periph/apb_can/regs/apb_can.json"

    def build_model(self):
        self.node = CanNode(self.dut, self.clk, BTR)
        self.model = CanModel()
        self.fifo_check_enabled = False
        self.irq_fifo_check = False
        self.checker_corrupt = os.environ.get('CAN_CHECKER_SELFTEST') == '1'
        self.cg = Covergroup('can.frames', 'CAN frame formats and FIFO behaviour')
        self.cg.point('format', {'std': 0, 'ext': 1})
        self.cg.point('kind', {'data': 0, 'remote': 1})
        self.cg.point('dlc', {str(i): i for i in range(9)})
        self.cg.cross('format_kind', ['format', 'kind'])
        self.cg.point('fifo', {str(i): i for i in range(5)})
        self.cg.point('filter', {'accept': 'accept', 'reject': 'reject'})
        self.cg.point('overflow', {'full': 'full'})
        self.cg.point('error', {'stuff': 1, 'form': 2, 'ack': 3, 'bit1': 4, 'bit0': 5, 'crc': 6})
        self.cg.point('mode', {'loopback': 4, 'silent': 2, 'selftest': 8, 'oneshot': 16})
        self.cg.point('confinement', {'warning': 1, 'passive': 2, 'busoff': 3, 'recovered': 4})
        self.cg.point('arbitration', {'dut_wins': 0, 'bfm_wins': 1})
        self.cg.point('fifo_command', {'release': 4, 'flush': 8})
        self.cg2 = Covergroup('can.irq_fifo', 'RX interrupt enable, FIFO occupancy and cause')
        self.cg2.point('enabled', {'disabled': 0, 'enabled': 1})
        self.cg2.point('level', {'empty': 0, 'partial': (1, 3), 'full': 4})
        self.cg2.point('cause', {'none': 0, 'rxne': 1, 'overflow': 2})
        self.cg2.cross('enable_level_cause', ['enabled', 'level', 'cause'],
                       ignore=lambda c: (c[1], c[2]) not in
                       {('empty', 'none'), ('partial', 'rxne'),
                        ('full', 'rxne'), ('full', 'overflow')})
        self.cg2.point('retry', {'retransmitted': 'retry', 'active_abort': 'abort'})

    def connect_model(self):
        self.ral.read_hooks['STATUS'] = self._status_read
        self.ral.read_hooks['INT_STAT'] = self._interrupt_read
        for name in ('RX_ID', 'RX_CTRL', 'RX_D0', 'RX_D1'):
            self.ral.read_hooks[name] = self._fifo_read

    def _interrupt_read(self, reg, item):
        # RXNE is a level interrupt, independent of the sticky event bits.
        if self.fifo_check_enabled:
            return int(bool(self.model.fifo)), 1
        return None

    def _status_read(self, reg, item):
        if not self.fifo_check_enabled:
            return None
        level = len(self.model.fifo)
        return ((level << 8) | (int(level != 0) << 7), 0x780)

    def _fifo_read(self, reg, item):
        if not self.fifo_check_enabled or not self.model.fifo:
            return None
        f = self.model.fifo[0]
        payload = (b'' if f.remote else f.data[:f.dlc]).ljust(8, b'\0')
        values = {'RX_ID': f.identifier,
                  'RX_CTRL': f.dlc | (int(f.remote) << 4) | (int(f.extended) << 5),
                  'RX_D0': int.from_bytes(payload[:4], 'little'),
                  'RX_D1': int.from_bytes(payload[4:], 'little')}
        masks = {'RX_ID': 0x1fffffff, 'RX_CTRL': 0x3f,
                 'RX_D0': 0xffffffff, 'RX_D1': 0xffffffff}
        if reg.name.startswith('RX_D'):
            start = 0 if reg.name == 'RX_D0' else 4
            count = max(0, min(4, (0 if f.remote else f.dlc) - start))
            masks[reg.name] = (1 << (8 * count)) - 1
        return values[reg.name], masks[reg.name]

    async def post_reset(self):
        cocotb.start_soon(self._pin_checker())

    async def _pin_checker(self):
        # Track accepted writes independently of RAL. The manual requires TX
        # recessive in INIT, SILENT and LBK, and IRQ low if all enables are 0.
        ctrl, int_en = 1, 0
        while True:
            await RisingEdge(self.clk)
            ctrl_prev = ctrl
            if (int(self.dut.psel.value) and int(self.dut.penable.value)
                    and int(self.dut.pclken.value) and int(self.dut.pwrite.value)
                    and int(self.dut.pstrb.value) & 1):
                addr = int(self.dut.paddr.value) & 0xfff
                data = int(self.dut.pwdata.value)
                if addr == self.ral['CTRL'].offset:
                    ctrl = data & 0x1f
                elif addr == self.ral['INT_EN'].offset:
                    int_en = data & 0xff
            await ReadOnly()
            tx = int(self.dut.can_tx_o.value)
            bus = int(self.dut.can_bus.value)
            peer = int(self.dut.bfm_tx.value)
            if bus != (tx & peer):
                self.sb._err('CAN wired-AND bus mismatch')
            # Integrator decision 2026-11-26: can_tx_o is registered, so entering
            # INIT/SILENT/LBK releases the pin one PCLK after the accepting edge
            # (build/jobs/pydv-can/note_init_tx_latency.html; documented latency, not a bug).
            if ctrl & 7 and ctrl_prev & 7 and tx != (0 if self.checker_corrupt else 1):
                self.sb._err('CAN TX must be recessive in INIT/SILENT/LBK')
            if self.irq_fifo_check:
                expected_irq = int(bool(int_en & 1 and self.model.fifo))
                if int(self.dut.irq_o.value) != expected_irq:
                    self.sb._err('RXNE IRQ mismatch: got %d expected %d' %
                                 (int(self.dut.irq_o.value), expected_irq))
            if not int_en and int(self.dut.irq_o.value):
                self.sb._err('CAN irq asserted with all interrupt enables clear')
            if len(self.sb.errors) > 20:
                return

    def drive_defaults(self):
        self.dut.bfm_tx.value = 1
        self.dut.bfm_rx_force.value = 0
        self.dut.bfm_rx_val.value = 1

    async def online(self, mode=0):
        await self.ral.write('BTR', BTR)
        await self.ral.write('CTRL', mode)
        await self.cycles(15 * self.node.cycles_per_bit)
        self.fifo_check_enabled = True

    def sample_frame(self, f):
        self.cg.sample(format=int(f.extended), kind=int(f.remote), dlc=f.dlc)

    async def send_frame(self, f):
        acked = await self.node.send(f)
        if not acked:
            self.sb._err('DUT failed to acknowledge %r' % (f,))
        self.model.receive(f)
        self.sample_frame(f)
        self.cg.sample(fifo=len(self.model.fifo), filter='accept' if self.model.accepts(f) else 'reject')
        if self.model.overflow:
            self.cg.sample(overflow='full')
        await self.cycles(4 * self.node.cycles_per_bit)

    async def check_level(self):
        st = await self.ral.read('STATUS')
        level = (st >> 8) & 7
        if level != len(self.model.fifo):
            self.sb._err('RX level %d expected %d' % (level, len(self.model.fifo)))
        self.cg.sample(fifo=level)

    async def pop(self):
        await self.check_level()
        if not self.model.fifo:
            return
        expected = self.model.fifo[0]
        ident = await self.ral.read('RX_ID')
        ctrl = await self.ral.read('RX_CTRL')
        d0 = await self.ral.read('RX_D0')
        d1 = await self.ral.read('RX_D1')
        data = (d0.to_bytes(4, 'little') + d1.to_bytes(4, 'little'))[:0 if ctrl & 16 else ctrl & 15]
        actual = CanFrame(ident & 0x1fffffff, bool(ctrl & 32), bool(ctrl & 16), ctrl & 15, data)
        self.sb.expect('can.rx', expected)
        self.sb.observe('can.rx', actual)
        await self.ral.write('CMD', 4)
        self.model.fifo.pop(0)
        self.cg.sample(fifo_command=4)
        await self.cycles(4)

    async def load_tx(self, f):
        await self.ral.write('TX_ID', f.identifier)
        await self.ral.write('TX_CTRL', f.dlc | (int(f.remote) << 4) | (int(f.extended) << 5))
        data = f.data.ljust(8, b'\0')
        await self.ral.write('TX_D0', int.from_bytes(data[:4], 'little'))
        await self.ral.write('TX_D1', int.from_bytes(data[4:8], 'little'))

    async def transmit(self, f):
        await self.load_tx(f)
        monitor = cocotb.start_soon(self.node.receive())
        await self.ral.write('CMD', 1)
        got = await monitor
        self.sb.expect('can.tx', f)
        self.sb.observe('can.tx', got)
        self.sample_frame(f)
        await self.cycles(4 * self.node.cycles_per_bit)


@pyuvm.test()
class can_regs(CanBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=('CTRL',))
        await self.reg_strobe_check(exclude=('CTRL',))
        await self.unmapped_check(16)
        await self.ral.write('CMD', 0)
        await self.ral.write('INT_STAT', 0xff)
        await self.ral.write('CTRL', 1)


@pyuvm.test()
class can_tx_std_ext(CanBase):
    async def body(self):
        await self.online()
        for ext in (False, True):
            for dlc in range(9):
                f = CanFrame((0x123 << 18) | (0x12345 if ext else 0), ext, False, dlc,
                             bytes(self.rng.getrandbits(8) for _ in range(dlc)))
                await self.transmit(f)
            await self.transmit(CanFrame(0x234 << 18, ext, True, 4))


@pyuvm.test()
class can_rx_filters(CanBase):
    async def body(self):
        await self.online()
        ident = 0x123 << 18
        await self.ral.write('AF_ID0', ident)
        await self.ral.write('AF_MSK0', 0x3ffc0000)
        await self.ral.write('AFC', 1)
        self.model.enabled = 1
        self.model.filters[0] = (ident, 0x3ffc0000)
        for f in (CanFrame(ident, dlc=2, data=b'\x12\x34'),
                  CanFrame(0x124 << 18, dlc=1, data=b'\x55'),
                  CanFrame(ident, True, dlc=0)):
            await self.send_frame(f)
            await self.check_level()
        await self.pop()
        await self.check_level()
        # Both filters enabled: either matching identifier is accepted.
        ident1 = 0x125 << 18
        await self.ral.write('AF_ID1', ident1 | (1 << 29))
        await self.ral.write('AF_MSK1', 0x3ffc0000)
        await self.ral.write('AFC', 3)
        self.model.enabled = 3
        self.model.filters[1] = (ident1 | (1 << 29), 0x3ffc0000)
        for f in (CanFrame(ident1, True, dlc=1, data=b'\x77'),
                  CanFrame(ident1, False, dlc=0),
                  CanFrame(ident, False, dlc=0)):
            await self.send_frame(f)
            await self.check_level()
        while self.model.fifo:
            await self.pop()


@pyuvm.test()
class can_rx_overflow(CanBase):
    async def body(self):
        await self.online()
        for i in range(5):
            await self.send_frame(CanFrame((0x100 + i) << 18, dlc=1, data=bytes([i])))
            await self.check_level()
        ints = await self.ral.read('INT_STAT')
        if not ints & 0x80:
            self.sb._err('RXOVF interrupt was not set')
        while self.model.fifo:
            await self.pop()
        await self.check_level()
        await self.send_frame(CanFrame(0x200 << 18, dlc=0))
        await self.ral.write("CMD", 8)
        self.model.fifo.clear()
        await self.cycles(4)
        await self.check_level()
        self.cg.sample(fifo_command=8)


@pyuvm.test()
class can_oneshot_abort(CanBase):
    async def body(self):
        await self.online(0x10)
        self.cg.sample(mode=16)
        f = CanFrame(0x123 << 18, dlc=1, data=b'\xa5')
        await self.load_tx(f)
        await self.ral.write('INT_EN', 0x14)
        await self.ral.write('CMD', 1)
        await self.cycles(180 * self.node.cycles_per_bit)
        st = await self.ral.read('STATUS')
        ec = await self.ral.read('ERRCNT')
        ints = await self.ral.read('INT_STAT')
        self.cg.sample(error=(st >> 12) & 7)
        if st & 1 or (st >> 12) & 7 != 3 or ec & 0x1ff != 8 or ints & 0x14 != 0x14:
            self.sb._err('one-shot ACK error: STATUS=%x ERRCNT=%x INT_STAT=%x' % (st, ec, ints))
        if not int(self.dut.irq_o.value):
            self.sb._err('enabled error interrupt did not assert irq')
        await self.ral.write('INT_STAT', 0xff)
        await self.ral.write('CTRL', 0)
        await self.ral.write('CMD', 1)
        await self.cycles(180 * self.node.cycles_per_bit)
        await self.ral.write('CMD', 2)
        await self.cycles(180 * self.node.cycles_per_bit)
        st = await self.ral.read('STATUS')
        ints = await self.ral.read('INT_STAT')
        if st & 1 or not ints & 4:
            self.sb._err('abort did not terminate pending request: STATUS=%x INT_STAT=%x' % (st, ints))


@pyuvm.test()
class can_loopback_silent_stm(CanBase):
    async def body(self):
        await self.online(4)
        self.cg.sample(mode=4)
        f = CanFrame(0x321 << 18, dlc=3, data=b'\x01\x02\x03')
        await self.load_tx(f)
        await self.ral.write('CMD', 1)
        await self.cycles(180 * self.node.cycles_per_bit)
        self.model.receive(f)
        if int(self.dut.can_tx_o.value) != 1:
            self.sb._err('loopback drove the external CAN bus dominant')
        await self.pop()
        await self.ral.write('CTRL', 1)
        await self.ral.write('CTRL', 8)
        self.cg.sample(mode=8)
        await self.cycles(15 * self.node.cycles_per_bit)
        await self.ral.write('CMD', 1)
        await self.cycles(180 * self.node.cycles_per_bit)
        st = await self.ral.read('STATUS')
        ints = await self.ral.read('INT_STAT')
        if st & 1 or not ints & 2:
            self.sb._err('self-test did not complete unacknowledged TX: STATUS=%x INT_STAT=%x' % (st, ints))
        await self.ral.write('CTRL', 1)
        await self.ral.write('CTRL', 2)
        self.cg.sample(mode=2)
        await self.cycles(15 * self.node.cycles_per_bit)
        acked = await self.node.send(f)
        if acked:
            self.sb._err('silent mode acknowledged a frame')
        self.model.receive(f)
        await self.pop()


@pyuvm.test()
class can_errors(CanBase):
    async def body(self):
        await self.online()
        f = CanFrame(0x120 << 18, dlc=2, data=b'\x55\xaa')
        for injection, lec in (('stuff', 1), ('form', 2), ('crc', 6)):
            await self.ral.write('INT_STAT', 0xff)
            await self.node.send(f, injection=injection)
            await self.cycles(30 * self.node.cycles_per_bit)
            st = await self.ral.read('STATUS')
            ints = await self.ral.read('INT_STAT')
            self.cg.sample(error=(st >> 12) & 7)
            if (st >> 12) & 7 != lec or not ints & 0x10:
                self.sb._err('%s: STATUS=%x INT_STAT=%x, expected LEC=%d and ERR' % (injection, st, ints, lec))

        from cocotb.triggers import FallingEdge
        from magpie_dv.agents.can import frame_bits
        await self.ral.write("CTRL", 0x10)
        await self.ral.write("INT_STAT", 0xff)
        await self.load_tx(f)
        wire, ack, _ = frame_bits(f)
        index = next(i for i in range(22, ack - 1) if wire[i] == 1)
        async def corrupt_bit():
            while True:
                await FallingEdge(self.clk)
                if int(self.dut.can_tx_o.value) == 0:
                    break
            await self.cycles(index * self.node.cycles_per_bit)
            self.dut.bfm_tx.value = 0
            await self.cycles(self.node.cycles_per_bit)
            self.dut.bfm_tx.value = 1
        injector = cocotb.start_soon(corrupt_bit())
        await self.ral.write("CMD", 1)
        await injector
        await self.cycles(40 * self.node.cycles_per_bit)
        st = await self.ral.read("STATUS")
        self.cg.sample(error=(st >> 12) & 7)
        if (st >> 12) & 7 != 4:
            self.sb._err("dominant bit injection: STATUS=%x, expected BIT1" % st)

        # A transceiver fault can make a transmitted dominant bit appear
        # recessive to this node; the physical wired-AND bus remains intact.
        await self.ral.write('INT_STAT', 0xff)
        await self.load_tx(f)
        index = next(i for i in range(22, ack - 1) if wire[i] == 0)

        async def force_recessive():
            while True:
                await FallingEdge(self.clk)
                if int(self.dut.can_tx_o.value) == 0:
                    break
            await self.cycles(index * self.node.cycles_per_bit)
            self.dut.bfm_rx_val.value = 1
            self.dut.bfm_rx_force.value = 1
            await self.cycles(self.node.cycles_per_bit)
            self.dut.bfm_rx_force.value = 0

        injector = cocotb.start_soon(force_recessive())
        await self.ral.write('CMD', 1)
        await injector
        await self.cycles(40 * self.node.cycles_per_bit)
        st = await self.ral.read('STATUS')
        ints = await self.ral.read('INT_STAT')
        self.cg.sample(error=(st >> 12) & 7)
        if (st >> 12) & 7 != 5 or not ints & 0x10:
            self.sb._err('recessive transceiver fault: STATUS=%x INT_STAT=%x, expected BIT0 and ERR' % (st, ints))


@pyuvm.test()
class can_rand(CanBase):
    async def body(self):
        await self.online()
        for _ in range(8 * self.cfg['scale']):
            ext = bool(self.rng.getrandbits(1))
            remote = bool(self.rng.getrandbits(1))
            dlc = self.rng.randrange(9)
            ident = self.rng.getrandbits(29) if ext else self.rng.getrandbits(11) << 18
            data = bytes(self.rng.getrandbits(8) for _ in range(0 if remote else dlc))
            await self.send_frame(CanFrame(ident, ext, remote, dlc, data))
            await self.pop()


@pyuvm.test()
class can_bus_off(CanBase):
    async def body(self):
        from cocotb.triggers import FallingEdge
        from magpie_dv.agents.can import frame_bits
        await self.online()
        f = CanFrame(0x321 << 18, dlc=2, data=b'\x55\xaa')
        await self.load_tx(f)
        _, ack, _ = frame_bits(f)

        async def corrupt_attempts():
            for _ in range(32):
                while True:
                    await FallingEdge(self.clk)
                    if int(self.dut.can_tx_o.value) == 0:
                        break
                await self.cycles((ack - 1) * self.node.cycles_per_bit)
                self.dut.bfm_tx.value = 0
                await self.cycles(self.node.cycles_per_bit)
                self.dut.bfm_tx.value = 1
                await self.cycles(15 * self.node.cycles_per_bit)

        injector = cocotb.start_soon(corrupt_attempts())
        await self.ral.write('CMD', 1)
        async def observe_confinement():
            while True:
                st = await self.ral.read('STATUS')
                if st & 0x10:
                    self.cg.sample(confinement=1)
                if st & 0x20:
                    self.cg.sample(confinement=2)
                if st & 0x40:
                    return
                await self.cycles(30 * self.node.cycles_per_bit)
        observer = cocotb.start_soon(observe_confinement())
        await injector
        await observer
        st = await self.ral.read('STATUS')
        ints = await self.ral.read('INT_STAT')
        ec = await self.ral.read('ERRCNT')
        if st & 0x40:
            self.cg.sample(confinement=3)
        if not st & 0x40 or st & 1 or ints & 0x44 != 0x44 or (ec & 0x1ff) < 256:
            self.sb._err('bus-off: STATUS=%x INT_STAT=%x ERRCNT=%x' % (st, ints, ec))
        await self.cycles(1500 * self.node.cycles_per_bit)
        st = await self.ral.read('STATUS')
        ec = await self.ral.read('ERRCNT')
        if not st & 0x60 and not ec & 0xff01ff:
            self.cg.sample(confinement=4)
        if st & 0x60 or ec & 0xff01ff:
            self.sb._err('bus-off recovery: STATUS=%x ERRCNT=%x' % (st, ec))


@pyuvm.test()
class can_arbitration(CanBase):
    async def body(self):
        from cocotb.triggers import FallingEdge
        await self.online(0x10)
        for dut_id, peer_id in ((0x100, 0x200), (0x200, 0x100)):
            dut_frame = CanFrame(dut_id << 18, dlc=1, data=b'\x5a')
            peer_frame = CanFrame(peer_id << 18, dlc=1, data=b'\xa5')
            await self.load_tx(dut_frame)
            await self.ral.write('INT_STAT', 0xff)

            async def start_peer():
                while True:
                    await FallingEdge(self.clk)
                    if int(self.dut.can_tx_o.value) == 0:
                        break
                return await self.node.send(peer_frame, arbitration=True)

            peer = cocotb.start_soon(start_peer())
            monitor = cocotb.start_soon(self.node.receive()) if dut_id < peer_id else None
            await self.ral.write('CMD', 1)
            acked, lost = await peer
            if dut_id < peer_id:
                got = await monitor
                self.sb.expect('can.tx', dut_frame)
                self.sb.observe('can.tx', got)
                if not lost:
                    self.sb._err('peer did not back off after losing arbitration')
                else:
                    self.cg.sample(arbitration=0)
            else:
                if lost or not acked:
                    self.sb._err('winning peer lost arbitration or was not acknowledged')
                self.model.receive(peer_frame)
                await self.pop()
                ints = await self.ral.read('INT_STAT')
                if not ints & 8:
                    self.sb._err('DUT did not report arbitration loss')
                else:
                    self.cg.sample(arbitration=1)
            await self.cycles(20 * self.node.cycles_per_bit)


@pyuvm.test()
class can_irq_fifo_retry(CanBase):
    async def body(self):
        from cocotb.triggers import FallingEdge
        await self.online()
        for enabled in (0, 1):
            await self.ral.write('INT_EN', enabled)
            await self.cycles(4)
            self.irq_fifo_check = True
            self.cg2.sample(enabled=enabled, level=0, cause=0)
            await self.cycles(4)
            for i in range(5):
                self.irq_fifo_check = False
                await self.send_frame(CanFrame((0x410 + i) << 18, dlc=0))
                await self.cycles(4)
                self.irq_fifo_check = True
                self.cg2.sample(enabled=enabled, level=len(self.model.fifo),
                                cause=2 if i == 4 else 1)
                await self.cycles(4)
            while self.model.fifo:
                self.irq_fifo_check = False
                await self.pop()
                await self.cycles(4)
                self.irq_fifo_check = True
                await self.cycles(4)
            self.irq_fifo_check = False
            await self.ral.write('INT_STAT', 0xff)
            self.model.overflow = False
        await self.ral.write('INT_EN', 0)
        f = CanFrame(0x345 << 18, dlc=2, data=b'\x12\x34')
        await self.load_tx(f)
        first = cocotb.start_soon(self.node.receive(acknowledge=False))
        await self.ral.write('CMD', 1)
        got = await first
        self.sb.expect('can.tx', f)
        self.sb.observe('can.tx', got)
        await self.cycles(12 * self.node.cycles_per_bit)
        second = await self.node.receive()
        self.sb.expect('can.tx', f)
        self.sb.observe('can.tx', second)
        await self.cycles(8 * self.node.cycles_per_bit)
        st = await self.ral.read('STATUS')
        ints = await self.ral.read('INT_STAT')
        ec = await self.ral.read('ERRCNT')
        if st & 1 or (ints & 0x12) != 0x12 or (ec & 0x1ff) != 7:
            self.sb._err('retry after ACK error: STATUS=%x INT_STAT=%x ERRCNT=%x' % (st, ints, ec))
        self.cg2.sample(retry='retry')
        await self.ral.write('INT_STAT', 0xff)
        await self.cycles(30 * self.node.cycles_per_bit)
        await self.load_tx(f)
        await self.ral.write('CMD', 1)
        while True:
            await FallingEdge(self.clk)
            if int(self.dut.can_tx_o.value) == 0:
                break
        await self.cycles(5 * self.node.cycles_per_bit)
        active = await self.ral.read('STATUS')
        if not active & 2:
            self.sb._err('ABORT stimulus did not reach active TX: STATUS=%x' % active)
        await self.ral.write('CMD', 2)
        await self.cycles(180 * self.node.cycles_per_bit)
        st = await self.ral.read('STATUS')
        ints = await self.ral.read('INT_STAT')
        if st & 1 or not ints & 4:
            self.sb._err('active abort failed: STATUS=%x INT_STAT=%x' % (st, ints))
        self.cg2.sample(retry='abort')


class ConfinementModel:
    """Manual's documented counter rules and sticky interrupt causes."""
    def __init__(self):
        self.tec = self.rec = self.lec = self.interrupts = 0
        self.enable = 0
        self.stable = True

    @property
    def passive(self):
        return self.tec >= 128 or self.rec >= 128

    def error(self, lec, transmit, oneshot=False):
        old_passive = self.passive
        self.lec = lec
        self.interrupts |= 0x10
        if transmit:
            if not (lec == 3 and old_passive):
                self.tec = min(256, self.tec + 8)
            if oneshot:
                self.interrupts |= 4
            if self.tec == 256:
                self.interrupts |= 0x44
        else:
            self.rec = min(255, self.rec + 1)
        if self.passive and not old_passive:
            self.interrupts |= 0x20

    def success(self, transmit):
        if transmit:
            self.tec = max(0, self.tec - 1)
            self.interrupts |= 2
        else:
            self.rec = 120 if self.rec > 127 else max(0, self.rec - 1)

    def status(self):
        return ((self.lec << 12) | (int(self.tec >= 96 or self.rec >= 96) << 4)
                | (int(self.passive) << 5) | (int(self.tec >= 256) << 6))


@pyuvm.test()
class can_err_confinement(CanBase):
    """Check counter and interrupt predictions at completed error boundaries."""
    def build_model(self):
        super().build_model()
        self.conf = ConfinementModel()

    def connect_model(self):
        super().connect_model()
        self.ral.read_hooks['ERRCNT'] = lambda reg, item: (
            self.conf.tec | (self.conf.rec << 16), 0xff01ff)
        self.ral.read_hooks['STATUS'] = lambda reg, item: (self.conf.status(), 0x7070)
        self.ral.read_hooks['INT_STAT'] = lambda reg, item: (self.conf.interrupts, 0xfe)
        self.ral.write_hooks['INT_STAT'] = self._clear_interrupt
        self.ral.write_hooks['INT_EN'] = self._enable_interrupt

    def _clear_interrupt(self, reg, item):
        if item.strb & 1:
            self.conf.interrupts &= ~(item.data & 0xfe)

    def _enable_interrupt(self, reg, item):
        if item.strb & 1:
            self.conf.enable = item.data & 0xff

    async def post_reset(self):
        await super().post_reset()
        cocotb.start_soon(self._confinement_irq())

    async def _confinement_irq(self):
        while True:
            await RisingEdge(self.clk)
            await ReadOnly()
            if self.conf.stable:
                expected = int(bool(self.conf.enable & self.conf.interrupts))
                if int(self.dut.irq_o.value) != expected:
                    self.sb._err('confinement IRQ mismatch expected %d' % expected)
                    return

    async def check_confinement(self):
        await self.ral.read('ERRCNT')
        await self.ral.read('STATUS')
        await self.ral.read('INT_STAT')

    async def body(self):
        from cocotb.triggers import FallingEdge
        from magpie_dv.agents.can import frame_bits
        await self.online(0x10)
        await self.ral.write('INT_EN', 0xfe)
        f = CanFrame(0x321 << 18, dlc=2, data=b'\x55\xaa')
        # Exercise receive warning and passive boundaries using CRC errors.
        for attempt in range(128):
            await self.ral.write('INT_STAT', 0xff)
            self.conf.stable = False
            await self.node.send(f, injection='crc')
            await self.cycles(30 * self.node.cycles_per_bit)
            self.conf.error(6, False)
            self.conf.stable = True
            await self.check_confinement()
        # A successful receive with REC above 127 sets REC to 120.
        self.conf.stable = False
        acked = await self.node.send(f)
        if not acked:
            self.sb._err('receiver did not ACK the recovery frame')
        await self.cycles(10 * self.node.cycles_per_bit)
        self.conf.success(False)
        self.conf.stable = True
        await self.check_confinement()
        await self.ral.write('CMD', 8)
        await self.load_tx(f)
        wire, ack, _ = frame_bits(f)
        index = next(i for i in range(22, ack - 1) if wire[i] == 0)
        for attempt in range(33):
            await self.ral.write('INT_STAT', 0xff)
            self.conf.stable = False
            async def inject():
                while True:
                    await FallingEdge(self.clk)
                    if int(self.dut.can_tx_o.value) == 0:
                        break
                await self.cycles(index * self.node.cycles_per_bit)
                self.dut.bfm_rx_val.value = 1
                self.dut.bfm_rx_force.value = 1
                await self.cycles(self.node.cycles_per_bit)
                self.dut.bfm_rx_force.value = 0
            injector = cocotb.start_soon(inject())
            await self.ral.write('CMD', 1)
            await injector
            await self.cycles(50 * self.node.cycles_per_bit)
            self.conf.error(5, True, oneshot=True)
            self.conf.stable = True
            await self.check_confinement()
            if self.conf.tec in (96, 128, 256):
                self.cg.sample(confinement={96: 1, 128: 2, 256: 3}[self.conf.tec])
            if self.conf.tec == 128:
                # An isolated passive node's missing ACK leaves TEC unchanged.
                await self.ral.write('INT_STAT', 0xff)
                self.conf.stable = False
                await self.ral.write('CMD', 1)
                await self.cycles(180 * self.node.cycles_per_bit)
                self.conf.error(3, True, oneshot=True)
                self.conf.stable = True
                await self.check_confinement()
                # A peer ACKs the next frame, decreasing TEC by one.
                await self.ral.write('INT_STAT', 0xff)
                self.conf.stable = False
                monitor = cocotb.start_soon(self.node.receive())
                await self.ral.write('CMD', 1)
                received = await monitor
                self.sb.expect('can.tx', f)
                self.sb.observe('can.tx', received)
                await self.cycles(10 * self.node.cycles_per_bit)
                self.conf.success(True)
                self.conf.stable = True
                await self.check_confinement()
        self.conf.stable = False
        await self.cycles(1450 * self.node.cycles_per_bit)
        self.conf.tec = self.conf.rec = 0
        self.conf.stable = True
        await self.check_confinement()
        self.cg.sample(confinement=4)


@pyuvm.test()
class can_fsm_bit0_fields(CanBase):
    """Force a dominant TX bit recessive in several parser fields."""
    def build_model(self):
        super().build_model()
        self.fsm_cov = Covergroup('can.fsm_bit0', 'Observed TX fault injection phase')
        self.fsm_cov.point('field', {'id_a': 2, 'rtra': 3, 'ide': 4, 'id_b': 5, 'rtr': 6, 'r1': 7,
                                     'r0': 8, 'dlc': 9, 'data': 10, 'crc': 11})
        self.fsm_cov.point('event', {'bit0': 'bit0'})
        self.fsm_cov.cross('field_event', ['field', 'event'])

    async def body(self):
        from cocotb.triggers import FallingEdge
        await self.online(0x10)
        for field in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11):
            extended = field not in (3, 4)
            ident = (0x321 << 18) | (self.rng.getrandbits(18) if extended else 0)
            f = CanFrame(ident, extended=extended, dlc=8,
                         data=bytes(self.rng.getrandbits(8) for _ in range(8)))
            await self.load_tx(f)
            await self.ral.write('INT_STAT', 0xff)

            async def inject():
                for _ in range(250 * self.node.cycles_per_bit):
                    await FallingEdge(self.clk)
                    bsp = self.dut.dut.u_bsp
                    # Wait for a stable dominant non-stuff bit early in its bit time.
                    if (int(bsp.fld.value) == field and int(bsp.txing.value)
                            and not int(bsp.stuff_now.value)
                            and int(self.dut.dut.u_btl.tx_pt.value)):
                        await FallingEdge(self.clk)
                        if int(self.dut.can_tx_o.value):
                            continue
                        self.dut.bfm_rx_val.value = 1
                        self.dut.bfm_rx_force.value = 1
                        sampled_fault = False
                        for _ in range(self.node.cycles_per_bit):
                            await FallingEdge(self.clk)
                            if (int(bsp.sample_pt.value) and int(bsp.fld.value) == field
                                    and not int(bsp.tx_bit.value) and int(bsp.b.value)):
                                self.fsm_cov.sample(field=field, event='bit0')
                                sampled_fault = True
                        self.dut.bfm_rx_force.value = 0
                        if not sampled_fault:
                            self.sb._err('BIT0 was not sampled in field %d' % field)
                        return True
                return False

            injector = cocotb.start_soon(inject())
            await self.ral.write('CMD', 1)
            if not await injector:
                self.sb._err('no suitable dominant bit in field %d' % field)
            await self.cycles(40 * self.node.cycles_per_bit)
            st = await self.ral.read('STATUS')
            ints = await self.ral.read('INT_STAT')
            if (st >> 12) & 7 != 5 or not ints & 0x10:
                self.sb._err('field %d: expected BIT0 and ERR, STATUS=%x INT_STAT=%x' % (field, st, ints))


@pyuvm.test()
class can_fsm_init_fields(CanBase):
    """Request INIT while a transmitted extended frame is in each field."""
    def build_model(self):
        super().build_model()
        self.fsm_init_cov = Covergroup('can.fsm_init', 'INIT write during frame field')
        self.fsm_init_cov.point('field', {str(i): i for i in range(2, 17)})
        self.fsm_init_cov.point('event', {'init': 'init'})
        self.fsm_init_cov.cross('field_event', ['field', 'event'])

    async def body(self):
        from cocotb.triggers import FallingEdge
        await self.online(0x18)  # one-shot and self-test, no peer ACK required
        for field in range(2, 17):
            f = CanFrame(self.rng.getrandbits(29), True, False, 8,
                         bytes(self.rng.getrandbits(8) for _ in range(8)))
            await self.load_tx(f)
            await self.ral.write('CMD', 1)
            bsp = self.dut.dut.u_bsp
            for _ in range(250 * self.node.cycles_per_bit):
                await FallingEdge(self.clk)
                if int(bsp.fld.value) == field:
                    break
            else:
                self.sb._err('INIT stimulus never reached field %d' % field)
                return

            async def observe_transition():
                previous = field
                for _ in range(8 * self.node.cycles_per_bit):
                    await FallingEdge(self.clk)
                    current = int(bsp.fld.value)
                    if current == 0:
                        if previous == field:
                            self.fsm_init_cov.sample(field=field, event='init')
                            return True
                        return False
                    previous = current
                return False

            observer = cocotb.start_soon(observe_transition())
            await self.ral.write('CTRL', 1)
            if not await observer:
                self.sb._err('INIT did not enter integration directly from field %d' % field)
            await self.ral.write('CTRL', 0x18)
            await self.cycles(15 * self.node.cycles_per_bit)


@pyuvm.test()
class can_fsm_resync_ts2(CanBase):
    """Inject an early recessive-to-dominant edge during receive TS2."""
    def build_model(self):
        super().build_model()
        self.resync_cov = Covergroup('can.fsm_resync', 'Observed bit timing transition')
        self.resync_cov.point('transition', {'ts2_ts1': 'ts2_ts1'})
        self.resync_cov.point('event', {'early_edge': 'early_edge'})
        self.resync_cov.cross('transition_event', ['transition', 'event'])

    async def body(self):
        from cocotb.triggers import FallingEdge
        await self.online()
        frame = CanFrame(0x7ff << 18, dlc=8, data=b'\xff' * 8)
        sender = cocotb.start_soon(self.node.send(frame))
        btl = self.dut.dut.u_btl
        for _ in range(100 * self.node.cycles_per_bit):
            await FallingEdge(self.clk)
            if (int(btl.seg.value) == 2 and int(btl.tqc.value) == 0
                    and int(btl.sampled.value) and not int(btl.hs_allowed.value)
                    and not int(btl.tx_dom.value) and int(btl.rx.value)):
                await FallingEdge(self.clk)
                await FallingEdge(self.clk)
                self.dut.bfm_rx_val.value = 0
                self.dut.bfm_rx_force.value = 1
                break
        else:
            self.sb._err('No suitable TS2 receive phase for resynchronization')
            await sender
            return
        hit = False
        for _ in range(self.node.cycles_per_bit):
            await FallingEdge(self.clk)
            if int(btl.seg.value) == 1 and int(btl.tx_pt.value):
                hit = True
                self.resync_cov.sample(transition='ts2_ts1', event='early_edge')
                break
        self.dut.bfm_rx_force.value = 0
        if not hit:
            self.sb._err('Early edge did not cause TS2 to TS1 resynchronization')
        await sender


@pyuvm.test()
class can_fsm_form_delimiters(CanBase):
    """Disturb transmitted ACK delimiter and EOF at the receive input."""
    def build_model(self):
        super().build_model()
        self.form_cov = Covergroup('can.fsm_form', 'Form errors by frame phase')
        self.form_cov.point('field', {'ack_delimiter': 14, 'eof': 15})
        self.form_cov.point('event', {'dominant': 'dominant'})
        self.form_cov.cross('field_event', ['field', 'event'])

    async def body(self):
        from cocotb.triggers import FallingEdge
        await self.online(0x18)
        bsp = self.dut.dut.u_bsp
        btl = self.dut.dut.u_btl
        for field in (14, 15):
            frame = CanFrame(self.rng.getrandbits(11) << 18, dlc=2,
                             data=bytes(self.rng.getrandbits(8) for _ in range(2)))
            await self.load_tx(frame)
            await self.ral.write('INT_STAT', 0xff)

            async def inject():
                for _ in range(200 * self.node.cycles_per_bit):
                    await FallingEdge(self.clk)
                    if int(bsp.fld.value) == field and int(bsp.txing.value) and int(btl.tx_pt.value):
                        self.dut.bfm_rx_val.value = 0
                        self.dut.bfm_rx_force.value = 1
                        for _ in range(self.node.cycles_per_bit):
                            await FallingEdge(self.clk)
                            if int(bsp.fld.value) == field and int(bsp.sample_pt.value) and not int(bsp.b.value):
                                self.dut.bfm_rx_force.value = 0
                                await FallingEdge(self.clk)
                                if int(bsp.fld.value) == 18:
                                    self.form_cov.sample(field=field, event='dominant')
                                    return True
                                return False
                        self.dut.bfm_rx_force.value = 0
                        return False
                return False

            task = cocotb.start_soon(inject())
            await self.ral.write('CMD', 1)
            if not await task:
                self.sb._err('Form fault not sampled in field %d' % field)
            await self.cycles(40 * self.node.cycles_per_bit)
            status = await self.ral.read('STATUS')
            interrupts = await self.ral.read('INT_STAT')
            if (status >> 12) & 7 != 2 or not interrupts & 0x10:
                self.sb._err('field %d: expected FORM and ERR, STATUS=%x INT_STAT=%x' %
                             (field, status, interrupts))

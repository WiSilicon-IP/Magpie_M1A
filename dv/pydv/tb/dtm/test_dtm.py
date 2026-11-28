# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Pin-only JTAG/DTM and single-hart Debug Module verification."""
import os
from collections import deque
import cocotb
import pyuvm
from cocotb.triggers import FallingEdge
from magpie_dv import MagpieTest, Covergroup
from magpie_dv.agents.jtag import JtagBfm, JtagMonitor, TRANS
from dm_model import DmReference

DATA0, DATA1, CONTROL, STATUS, HARTINFO, ABSTRACTCS, COMMAND, NEXTDM = (4, 5, 16, 17, 18, 22, 23, 29)


class HartModel:
    def __init__(self, test):
        self.t = test
        self.regs = {i: test.rng.getrandbits(32) for i in range(0x1000, 0x1020)}
        self.regs[0x7b0] = 0x40000003
        self.error = False
        self.halted = False
        self.countdown = None
        self.target = False
        self.resume_requests = 0

    async def run(self):
        d = self.t.dut
        while True:
            await FallingEdge(self.t.clk)
            if int(d.halt_req.value) and not self.halted and self.countdown is None:
                self.target, self.countdown = True, self.t.rng.randint(1, 5)
            if int(d.resume_req.value):
                self.resume_requests += 1
            if int(d.resume_req.value) and self.halted:
                self.target, self.countdown = False, self.t.rng.randint(1, 5)
            if self.countdown is not None:
                self.countdown -= 1
                if self.countdown <= 0:
                    self.halted, self.countdown = self.target, None
            self.t.model.tick(self, int(d.hart_havereset.value))
            d.hart_halted.value = int(self.halted)
            if int(d.acc_en.value):
                regno = int(d.acc_regno.value)
                write = int(d.acc_write.value)
                actual = (write, regno, int(d.acc_wdata.value) if write else None)
                if not self.t.expected_accesses:
                    self.t.sb._err('unexpected hart abstract access %r' % (actual,))
                else:
                    expected = self.t.expected_accesses.popleft()
                    self.t.check('hart abstract access', actual, expected)
                d.acc_err.value = int(self.error or regno not in self.regs)
                d.acc_rdata.value = self.regs.get(regno, 0)
                if int(d.acc_write.value) and not self.error and regno in self.regs:
                    self.regs[regno] = int(d.acc_wdata.value)
            else:
                d.acc_err.value = 0


class DtmBase(MagpieTest):
    APB = False
    CLK, RST, RST_ACTIVE_LOW, SPEC = 'clk', 'rst', False, None
    TIMEOUT_NS = 20_000_000

    def build_model(self):
        phase = os.getenv('PYDV_TCK_PHASE', '0')
        phase = self.rng.uniform(0, self.PERIOD_NS) if phase == 'random' else float(phase)
        raw = [x.strip().lower() for x in os.getenv('PYDV_DM_WAIVE', '').split(',')]
        self.waivers = {int(x.replace('rtl_bug_', '').replace('bug_', '')) for x in raw if x and x != 'all'}
        if 'all' in raw: self.waivers.update(range(1, 6))
        self.waived = set()
        self.bfm = JtagBfm(self.dut, self.PERIOD_NS * float(os.getenv('PYDV_TCK_RATIO', '8')),
                           self.rng, phase,
                           float(os.getenv('PYDV_TCK_JITTER', '0')))
        self.mon = JtagMonitor(self.dut, self.transaction)
        self.bfm.scan_callback = self.check_scan
        self.pending_op = None
        self.mon_reads = self.mon_writes = 0
        self.expected_accesses = deque()
        self.hart = HartModel(self)
        self.model = DmReference()
        self.cov = Covergroup('dtm.tap', 'TAP transitions and instructions')
        self.cov.point('transition', {'%s.%d' % (s, b): '%s.%d' % (s, b) for s in TRANS for b in (0, 1)})
        self.cov.point('ir', {'idcode':1, 'dtmcs':16, 'dmi':17, 'unknown':0, 'bypass':31})
        self.dm_cov = Covergroup('dtm.dm', 'DMI operations and registers')
        self.dm_cov.point('access', {'%s.%s' % (n, op): '%s.%s' % (n, op) for n in ('data0','data1','control','status','hartinfo','abstractcs','command','nextdm','unmapped') for op in ('read','write')})
        # dm.v:245 always returns success; dtm.v:190-195 completes the
        # pending request in one clk and never generates a busy response.
        self.dm_cov.point('status', {'success':0})
        self.dm_cov.point('op', {'read':1, 'write':2})
        self.dm_cov.cross('op_x_status', ['op', 'status'])
        # dm.v:276-279, 311-318 and 355-367 assign only 0, 2 and 4;
        # even acc_err maps to unsupported (2), not exception (3).
        self.dm_cov.point('cmderr', {'none':0, 'unsupported':2, 'halt_resume':4})
        self.dm_cov.point('sequence', {'halt':'halt', 'resume':'resume', 'ndmreset':'ndmreset', 'havereset':'havereset'})

    def transaction(self, txn):
        if txn['kind'] == 'IR': self.cov.sample(ir=txn['bits_in'])
        elif txn['ir'] == 17 and txn['n'] == 41:
            op = txn['bits_in'] & 3
            if op == 0 and self.pending_op is not None:
                self.dm_cov.sample(status=txn['bits_out'] & 3, op=self.pending_op)
                self.pending_op = None
            elif op in (1, 2):
                self.pending_op = op
            if op in (1,2):
                if op == 1:
                    self.mon_reads += 1
                else:
                    self.mon_writes += 1
                names = {4:'data0',5:'data1',16:'control',17:'status',18:'hartinfo',22:'abstractcs',23:'command',29:'nextdm'}
                self.dm_cov.sample(access=names.get((txn['bits_in'] >> 34) & 127, 'unmapped') + ('.read' if op == 1 else '.write'))

    def check_scan(self, kind, value, n, captured):
        if not self.mon.transactions:
            self.sb._err('monitor missed scan')
            return
        txn = self.mon.transactions[-1]
        self.check('monitor scan', (txn['kind'], txn['bits_in'], txn['n'], txn['bits_out']),
                   (kind, value & ((1 << n)-1), n, captured))

    def drive_defaults(self):
        d = self.dut
        d.sys_rst_n.value = 0
        d.tck.value = d.tdi.value = 0
        d.tms.value = 1
        d.hart_halted.value = d.hart_havereset.value = 0
        d.acc_rdata.value = d.acc_err.value = 0

    async def post_reset(self):
        self.dut.sys_rst_n.value = 1
        self.bfm.start()
        self.mon.start()
        cocotb.start_soon(self.hart.run())
        await self.bfm.reset()
        await self.wr(CONTROL, 0x10000001)

    def waive(self, bug):
        if bug not in self.waivers: return False
        if bug not in self.waived:
            self.dut._log.warning('WAIVED rtl_bug_%d', bug)
            self.waived.add(bug)
        return True

    def check(self, name, actual, expected):
        bugs = {'dmactive resets data0': 1, 'inactive DM ignores data1 write': 1,
                'haltreq suppresses resumereq': 3,
                'required debug memory mechanism': 4, 'unsupported postexec': 5}
        known = ((name == 'dmactive resets data0' and actual == 0x12345678 and expected == 0) or
                 (name == 'inactive DM ignores data1 write' and actual == 0x87654321 and expected == 0) or
                 (name == 'haltreq suppresses resumereq' and actual == expected + 1) or
                 (name == 'required debug memory mechanism' and actual is False and expected is True) or
                 (name == 'unsupported postexec' and actual == 0 and expected == 2))
        if known and self.waive(bugs[name]):
            expected = actual
        self.sb.expect(name, expected)
        self.sb.observe(name, actual)

    async def rd(self, addr):
        got = await self.bfm.dmi_read(addr)
        expected = self.model.expected(addr, self.hart)
        if expected is not None:
            value, mask = expected
            self.check('model register 0x%02x' % addr, got & mask, value & mask)
        return got

    async def wr(self, addr, value):
        if (addr == COMMAND and self.model.active and not self.model.cmderr
                and not (value >> 24) and ((value >> 20) & 7) == 2
                and not (value & (1 << 18)) and value & (1 << 17)
                and self.hart.halted):
            write = (value >> 16) & 1
            self.expected_accesses.append((write, value & 0xffff,
                                           self.model.data[0] if write else None))
        await self.bfm.dmi_write(addr, value)
        old_data, old_ack, old_active = self.model.data[:], self.model.resumeack, self.model.active
        self.model.write(addr, value, self.hart)
        if 1 in self.waivers:
            if addr == CONTROL and not (value & 1) and old_data != self.model.data:
                self.waive(1)
                self.model.data = old_data
            elif addr in (DATA0, DATA1) and not old_active:
                self.waive(1)
                self.model.data[addr - DATA0] = value & 0xffffffff
        if addr == CONTROL and not (value & (1 << 30)) and old_ack and self.waive(2):
            self.model.resumeack = self.model.resume_pending = False
        if (addr == COMMAND and value & (1 << 18) and not (value & (1 << 17))
                and not (value >> 24) and ((value >> 20) & 7) == 2
                and self.model.cmderr == 2 and self.waive(5)):
            self.model.cmderr = 0

    async def drain(self):
        await self.cycles(5)
        self.check('dmi_reads', int(self.dut.dmi_reads.value), self.bfm.reads)
        self.check('dmi_writes', int(self.dut.dmi_writes.value), self.bfm.writes)
        self.check('monitor DMI reads', self.mon_reads, self.bfm.reads)
        self.check('monitor DMI writes', self.mon_writes, self.bfm.writes)
        self.check('pending hart accesses', len(self.expected_accesses), 0)
        for state, bit, _ in self.mon.transitions:
            self.cov.sample(transition='%s.%d' % (state, bit))


@pyuvm.test()
class jtag_sys_reset(DtmBase):
    async def body(self):
        await self.wr(DATA0, 0x12345678)
        await self.wr(CONTROL, 0x80000003)
        await self.cycles(8)
        self.check('halt before system reset', int(self.dut.halt_req.value), 1)
        await FallingEdge(self.clk)
        self.dut.sys_rst_n.value = 0
        await self.cycles(3)
        self.check('halt gated by system reset', int(self.dut.halt_req.value), 0)
        self.check('resume gated by system reset', int(self.dut.resume_req.value), 0)
        self.check('access gated by system reset', int(self.dut.acc_en.value), 0)
        self.check('ndmreset survives system reset', int(self.dut.ndmreset.value), 1)
        self.check('DMI survives system reset', await self.bfm.dmi_read(DATA0), 0x12345678)
        status = await self.bfm.dmi_read(STATUS)
        self.check('hart unavailable during system reset', status & 0xf00, 0)
        self.check('unavailable status', (status >> 12) & 3, 3)
        self.check('havereset during system reset', (status >> 18) & 3, 3)
        # A command issued while the hart endpoint is reset must be aborted,
        # and the DM must retain the resulting halt/resume error until W1C.
        await self.bfm.dmi_write(COMMAND, (2 << 20) | (1 << 17) | 0x1001)
        self.check('command during system reset',
                   (await self.bfm.dmi_read(ABSTRACTCS) >> 8) & 7, 4)
        self.check('abstract access remains gated', int(self.dut.acc_en.value), 0)
        await self.bfm.dmi_write(ABSTRACTCS, 7 << 8)
        self.check('reset command error cleared',
                   (await self.bfm.dmi_read(ABSTRACTCS) >> 8) & 7, 0)
        await FallingEdge(self.clk)
        self.dut.sys_rst_n.value = 1
        await self.cycles(3)
        self.check('halt request discarded', int(self.dut.halt_req.value), 0)
        self.check('data retained after system reset', await self.bfm.dmi_read(DATA0), 0x12345678)
        await self.bfm.dmi_write(CONTROL, 1)


@pyuvm.test()
class jtag_idcode(DtmBase):
    async def body(self):
        self.check('idcode', await self.bfm.read_idcode(), 0x10a98ad3)

@pyuvm.test()
class jtag_tap_walk(DtmBase):
    async def body(self):
        await self.bfm.tap_walk()
        # Exercise both outgoing transitions of every TAP state. Each walk
        # starts from reset so arbitrary IR shifts cannot pollute later walks.
        for target in TRANS:
            queue = deque([('RTI', [])])
            seen = {'RTI'}
            while queue:
                state, path = queue.popleft()
                if state == target:
                    break
                for bit in (0, 1):
                    nxt = TRANS[state][bit]
                    if nxt not in seen:
                        seen.add(nxt)
                        queue.append((nxt, path + [bit]))
            for bit in (0, 1):
                await self.bfm.reset()
                for step in path + [bit]:
                    await self.bfm.cycle(step)
        await self.bfm.reset()
        self.check('walk_states', {x[0] for x in self.mon.transitions}, set(TRANS))
        self.check('after_walk', await self.bfm.read_idcode(), 0x10a98ad3)

@pyuvm.test()
class jtag_ir_unknown(DtmBase):
    async def body(self):
        for ir in (0, 31):
            await self.bfm.ir_scan(ir)
            self.check('bypass', await self.bfm.dr_scan(0b10110, 5), 0b01100)

@pyuvm.test()
class jtag_dtmcs(DtmBase):
    async def body(self):
        self.check('dtmcs', await self.bfm.read_dtmcs(), 0x71)
        await self.bfm.dmireset()
        self.check('dtmcs_reset', await self.bfm.read_dtmcs(), 0x71)

@pyuvm.test()
class jtag_dmi_rw(DtmBase):
    async def body(self):
        for a in (DATA0, DATA1):
            for v in (0, 0xffffffff, 0xa55a1234):
                await self.wr(a,v)
                self.check('data', await self.rd(a), v)
        self.check('hartinfo', await self.rd(HARTINFO), 0x001027b0)
        self.check('nextdm', await self.rd(NEXTDM), 0)
        self.check('status', await self.rd(STATUS), 0xc82)
        self.check('abstractcs', await self.rd(ABSTRACTCS), 2)
        await self.wr(CONTROL, 1)
        await self.wr(DATA0, 0x12345678)
        await self.wr(CONTROL, 0)
        self.check('dmactive resets data0', await self.rd(DATA0), 0)
        await self.wr(DATA1, 0x87654321)
        self.check('inactive DM ignores data1 write', await self.rd(DATA1), 0)

@pyuvm.test()
class jtag_dmi_busy(DtmBase):
    async def body(self):
        for i in range(5):
            await self.bfm.dmi_write(DATA0, i, idle=0)
            self.check('back_to_back', await self.bfm.dmi_read(DATA0, idle=0), i)

@pyuvm.test()
class jtag_halt_resume(DtmBase):
    async def body(self):
        await self.wr(CONTROL, 0x80000001)
        self.check('halted', (await self.rd(STATUS) >> 8) & 15, 3)
        self.dm_cov.sample(sequence='halt')
        await self.wr(CONTROL, 0x40000001)
        self.check('resumed', (await self.rd(STATUS) >> 8) & 15, 12)
        self.check('resumeack', (await self.rd(STATUS) >> 16) & 3, 3)
        self.dm_cov.sample(sequence='resume')
        await self.wr(CONTROL, 0x80000001)
        self.check('rehalted', (await self.rd(STATUS) >> 8) & 15, 3)
        before = self.hart.resume_requests
        await self.wr(CONTROL, 0xc0000001)
        self.check('haltreq suppresses resumereq', self.hart.resume_requests, before)

@pyuvm.test()
class jtag_abstract_regs(DtmBase):
    async def body(self):
        await self.wr(CONTROL, 1)
        await self.wr(COMMAND, (2<<20)|(1<<17)|0x1001)
        err = ((await self.rd(ABSTRACTCS)) >> 8) & 7
        self.dm_cov.sample(cmderr=err)
        self.check('running command', err, 4)
        await self.wr(ABSTRACTCS, 7<<8)
        await self.wr(CONTROL, 0x80000001)
        await self.wr(CONTROL, 1)  # Debugger clears haltreq before commands.
        for reg in (0x1001, 0x101f, 0x7b0):
            value = self.rng.getrandbits(32)
            await self.wr(DATA0, value)
            await self.wr(COMMAND, (2<<20)|(1<<17)|(1<<16)|reg)
            await self.wr(DATA0, 0)
            await self.wr(COMMAND, (2<<20)|(1<<17)|reg)
            self.check('abstract_readback', await self.rd(DATA0), value)
        await self.wr(COMMAND, 1<<24)
        err = ((await self.rd(ABSTRACTCS)) >> 8) & 7
        self.dm_cov.sample(cmderr=err)
        self.check('unsupported', err, 2)
        # A sticky error inhibits later commands until every set bit is cleared.
        before = self.hart.regs[0x1001]
        await self.wr(DATA0, before ^ 0xffffffff)
        await self.wr(COMMAND, (2<<20)|(1<<17)|(1<<16)|0x1001)
        self.check('sticky cmderr inhibits transfer', self.hart.regs[0x1001], before)
        await self.wr(ABSTRACTCS, 1<<8)
        self.check('W1C preserves unwritten error bit', (await self.rd(ABSTRACTCS) >> 8) & 7, 2)
        await self.wr(ABSTRACTCS, 7<<8)
        self.check('clear_error', (await self.rd(ABSTRACTCS) >> 8) & 7, 0)
        self.dm_cov.sample(cmderr=0)
        for size in (0, 1, 3, 4, 5, 6, 7):
            await self.wr(COMMAND, (size<<20)|(1<<17)|0x1001)
            self.check('unsupported access size %d' % size,
                       (await self.rd(ABSTRACTCS) >> 8) & 7, 2)
            await self.wr(ABSTRACTCS, 7<<8)
        self.hart.error = True
        await self.wr(COMMAND, (2<<20)|(1<<17)|0x1001)
        self.check('injected access error', (await self.rd(ABSTRACTCS) >> 8) & 7, 2)
        self.hart.error = False
        await self.wr(ABSTRACTCS, 7<<8)
        # Full 0.13.2 requires at least one memory access mechanism.
        abstractcs = await self.rd(ABSTRACTCS)
        sbcs = await self.rd(0x38)
        await self.wr(COMMAND, (2 << 24) | (2 << 20))
        memory_error = (await self.rd(ABSTRACTCS) >> 8) & 7
        has_memory = bool((abstractcs >> 24) & 31 or (sbcs >> 29) & 7 or memory_error != 2)
        self.check('required debug memory mechanism', has_memory, True)
        await self.wr(ABSTRACTCS, 7 << 8)
        # A postexec request cannot succeed when neither a program buffer nor
        # an implicit ebreak is advertised. No register transfer is requested.
        await self.wr(COMMAND, (2 << 20) | (1 << 18))
        self.check('unsupported postexec', (await self.rd(ABSTRACTCS) >> 8) & 7, 2)

@pyuvm.test()
class jtag_ndmreset(DtmBase):
    async def body(self):
        await self.wr(CONTROL, 3)
        self.check('ndmreset asserted', int(self.dut.ndmreset.value), 1)
        await self.wr(CONTROL, 1)
        self.check('ndmreset cleared', int(self.dut.ndmreset.value), 0)
        self.dm_cov.sample(sequence='ndmreset')

@pyuvm.test()
class jtag_havereset(DtmBase):
    async def body(self):
        await FallingEdge(self.clk)
        self.dut.hart_havereset.value = 1
        await self.cycles(3)
        self.dut.hart_havereset.value = 0
        self.check('havereset', (await self.rd(STATUS) >> 18) & 3, 3)
        await self.wr(CONTROL, (1<<28)|1)
        self.check('ackhavereset', (await self.rd(STATUS) >> 18) & 3, 0)
        self.dm_cov.sample(sequence='havereset')

@pyuvm.test()
class jtag_rand(DtmBase):
    async def body(self):
        # Exercise read-only, write-only, and unimplemented register accesses.
        for addr in (CONTROL, STATUS, HARTINFO, ABSTRACTCS, COMMAND, NEXTDM, 0x7f):
            await self.rd(addr)
        for addr in (STATUS, HARTINFO, NEXTDM, 0x7f):
            await self.wr(addr, 0xffffffff)
        self.check('hartinfo remains read-only', await self.rd(HARTINFO), 0x001027b0)
        self.check('nextdm remains read-only', await self.rd(NEXTDM), 0)
        self.check('unmapped', await self.rd(0x7f), 0)
        expected = {DATA0:0, DATA1:0}
        for _ in range(20*self.cfg['scale']):
            addr = self.rng.choice((DATA0, DATA1))
            if self.rng.getrandbits(1):
                expected[addr] = self.rng.getrandbits(32)
                await self.wr(addr, expected[addr])
            else:
                self.check('random_data', await self.rd(addr), expected[addr])


@pyuvm.test()
class jtag_tck_stress(DtmBase):
    async def body(self):
        data_regs = {DATA0: 0, DATA1: 0}
        last_response = [CONTROL << 34]  # post_reset's dmcontrol write read the reset value
        def verify_scan(kind, value, n, captured):
            self.check_scan(kind, value, n, captured)
            if kind == 'IR':
                self.check('stress IR bits', captured, 1)
            elif n == 41:
                self.check('stress DMI scan bits', captured, last_response[0])
                op, addr = value & 3, (value >> 34) & 127
                if op in (1, 2):
                    last_response[0] = (addr << 34) | (data_regs[addr] << 2)
                    if op == 2:
                        data_regs[addr] = (value >> 2) & 0xffffffff
        self.bfm.scan_callback = verify_scan
        for _ in range(50 * self.cfg['scale']):
            ir = self.rng.choice((1, 16))
            self.check('stress IR capture', await self.bfm.ir_scan(ir), 1)
            if self.rng.getrandbits(1):
                for bit in (1, 0, 0): await self.bfm.cycle(bit)
                captured = await self.bfm.cycle(1, 0)
                for bit in (0, 0, 1, 0): await self.bfm.cycle(bit)
                for i in range(1, 32):
                    captured |= (await self.bfm.cycle(int(i == 31), 0) << i)
                await self.bfm.cycle(1)
                await self.bfm.cycle(0)
                self.check('stress paused DR', captured, 0x10a98ad3 if ir == 1 else 0x71)
            else:
                self.check('stress DR', await self.bfm.dr_scan(0, 32), 0x10a98ad3 if ir == 1 else 0x71)
            addr, data, idle = self.rng.choice((DATA0, DATA1)), self.rng.getrandbits(32), self.rng.randrange(4)
            await self.bfm.dmi_write(addr, data, idle=idle)
            self.check('stress DMI data', await self.bfm.dmi_read(addr, idle=idle), data)

# Cocotb 2.x has no SimSkip exception: its test decorator emits a real
# <skipped/> result. Evaluate against the elaborated top at discovery time.
from axi4_lite import Axi4MemSlave
from sba_model import SbaReference, SBCS, SBADDRESS0, SBDATA0, BUSY, BUSYERROR, ERROR, READONDATA
from cocotb.utils import get_sim_time
SBA_PREFIX = os.getenv('PYDV_SBA_PREFIX', '')
SBA_SKIP = not SBA_PREFIX or not hasattr(cocotb.top, SBA_PREFIX + 'awvalid')

class SbaBase(DtmBase):
    TIMEOUT_NS = 2_000_000_000

    def build_model(self):
        super().build_model()
        self.axi = Axi4MemSlave(self.dut, self.clk, self.rng, SBA_PREFIX,
                                aw_delay=3, w_delay=3, ar_delay=3, b_latency=3, r_latency=3,
                                read_size_hint=lambda: (getattr(self, 'sba_config', 2 << 17) >> 17) & 7)
        self.sba_cov = Covergroup('dtm.sba', 'SBA configuration and results')
        self.sba_cov.point('size', {'8':0, '16':1, '32':2, 'unsupported':3})
        self.sba_cov.point('increment', {'off':0, 'on':1})
        self.sba_cov.point('readondata', {'off':0, 'on':1})
        # dm.v implements no SBA timeout (optional in debug spec 0.13.2), so sberror=1 is not a bin.
        self.sba_cov.point('error', {'none':0, 'bus':2, 'alignment':3, 'size':4, 'other':7})
        # Integrator 2026-11-27: the former 4-way cross (96 bins) counted impossible combinations
        # (e.g. 8-bit access with an alignment error, unsupported size with no error). Keep the
        # meaningful crosses only and ignore what the spec makes unreachable.
        self.sba_cov.cross('configuration', ['size', 'increment', 'readondata'],
                           ignore=lambda c: c[0] == 'unsupported')
        self.sba_cov.cross('size_x_error', ['size', 'error'],
                           ignore=lambda c: (c[0] == 'unsupported') != (c[1] == 'size') or
                                            (c[0] == '8' and c[1] == 'alignment'))
        self.sba_cov.point('busyerror', {'read_data':'read_data', 'write_data':'write_data', 'write_address':'write_address', 'clear':'clear'})

    async def post_reset(self):
        cocotb.start_soon(self.axi.run())
        await super().post_reset()
        initial_sbcs = await self.bfm.dmi_read(SBCS)
        self.sba = SbaReference(initial_sbcs)
        self.check('SBA reset fields', initial_sbcs & 0xe07fffff & ~0x18,
                   self.sba.sbcs() & 0xe07fffff & ~0x18)
        self.check('sbversion', self.sba.version, 1)
        self.check('sbasize', self.sba.sbasize, 32)
        self.check('advertised access sizes', self.sba.supported, {0, 1, 2})

    async def cfg_sba(self, size=2, inc=False, roa=False, rod=False, clear=0):
        self.sba_config = SbaReference.config(size, inc, roa, rod)
        await self.bfm.dmi_write(SBCS, self.sba_config | clear)
        self.sba_cov.sample(size=size if size < 3 else 3, increment=int(inc), readondata=int(rod), error=0)

    async def wait_sba(self):
        for _ in range(1000):
            value = await self.bfm.dmi_read(SBCS)
            if not value & BUSY: return value
        self.sb._err('SBA busy timeout')
        return value

    async def put(self, address, data):
        await self.bfm.dmi_write(SBADDRESS0, address)
        await self.bfm.dmi_write(SBDATA0, data)
        return await self.wait_sba()

    async def get(self, address):
        await self.bfm.dmi_write(SBADDRESS0, address)
        await self.wait_sba()
        return await self.bfm.dmi_read(SBDATA0)

    def verify_tx(self, tx, channel, address, size, data=None):
        self.check('AXI transaction header', (tx['channel'], tx['addr'], tx['size'], tx['len'], tx['burst']),
                   (channel, address & ~(self.axi.width - 1), size, 0, 1))
        if data is not None:
            lane = address % self.axi.width
            self.check('AXI strobe', tx['strb'], [((1 << (1 << size))-1) << lane])
            mask = (1 << (8 << size))-1
            self.check('AXI write data', (tx['data'][0] >> (lane*8)) & mask, data & mask)

class _sba_rw_32(SbaBase):
    async def body(self):
        for size in sorted(self.sba.supported):
            await self.cfg_sba(size, roa=True)
            for _ in range(4 * self.cfg['scale']):
                address = 0x100 + self.rng.randrange(0, 128 // (1 << size)) * (1 << size)
                value = self.rng.getrandbits(8 << size)
                # Avoid read-on-address during writes.
                await self.cfg_sba(size)
                await self.put(address, value)
                self.verify_tx(self.axi.transactions[-1], 'aw', address, size, value)
                await self.cfg_sba(size, roa=True)
                self.check('SBA readback', await self.get(address) & ((1 << (8 << size))-1), value)
                self.verify_tx(self.axi.transactions[-1], 'ar', address, size)

class _sba_autoincrement(SbaBase):
    async def body(self):
        vals = [self.rng.getrandbits(32) for _ in range(8)]
        await self.cfg_sba(inc=True)
        await self.bfm.dmi_write(SBADDRESS0, 0x400)
        for value in vals:
            await self.bfm.dmi_write(SBDATA0, value)
            await self.wait_sba()
        self.check('write increment', await self.bfm.dmi_read(SBADDRESS0), 0x420)
        await self.cfg_sba(inc=True, roa=True, rod=True)
        await self.bfm.dmi_write(SBADDRESS0, 0x400)
        for index, value in enumerate(vals):
            await self.wait_sba()
            if index == len(vals)-1:
                await self.cfg_sba(inc=True)
            self.check('increment read', await self.bfm.dmi_read(SBDATA0), value)
        for i, tx in enumerate([t for t in self.axi.transactions if t['channel']=='aw']):
            self.verify_tx(tx, 'aw', 0x400 + 4*i, 2, vals[i])
        reads = [t for t in self.axi.transactions if t['channel'] == 'ar']
        self.check('increment read transaction count', len(reads), len(vals))
        for i, tx in enumerate(reads):
            self.verify_tx(tx, 'ar', 0x400 + 4*i, 2)

class _sba_readonaddr(SbaBase):
    async def body(self):
        self.axi.mem.update({0x600+i: b for i,b in enumerate((0x78,0x56,0x34,0x12))})
        await self.cfg_sba(roa=True)
        self.check('readonaddr data', await self.get(0x600), 0x12345678)
        self.verify_tx(self.axi.transactions[-1], 'ar', 0x600, 2)

class _sba_errors(SbaBase):
    async def body(self):
        self.axi.error_ranges.extend([(0x800,0x804,2), (0x900,0x904,3)])
        for address, error in ((0x800,2), (0x900,2), (0xa01,3)):
            await self.cfg_sba()
            result = await self.put(address, 0x12345678)
            self.check('SBA error', (result & ERROR) >> 12 in (error, 7), True)
            before = len(self.axi.transactions)
            await self.put(0xb00, 123)
            self.check('sticky error inhibits access', len(self.axi.transactions), before)
            await self.cfg_sba(clear=ERROR)
            self.check('sberror W1C', (await self.bfm.dmi_read(SBCS)) & ERROR, 0)
            self.sba_cov.sample(size=2, increment=0, readondata=0, error=error)
        await self.cfg_sba(size=7)
        before = len(self.axi.transactions)
        result = await self.put(0xb00, 1)
        self.check('unsupported size', (result & ERROR) >> 12 in (4, 7), True)
        self.check('unsupported size inhibits AXI', len(self.axi.transactions), before)
        self.sba_cov.sample(size=3, increment=0, readondata=0, error=4)
        await self.cfg_sba(clear=ERROR)
        # A Lite read has no size/strobe pins: an error in any byte of the
        # returned bus word must be visible even for an 8-bit SBA access.
        self.axi.error_ranges.append((0xd03, 0xd04, 2))
        await self.cfg_sba(size=0, roa=True)
        await self.bfm.dmi_write(SBADDRESS0, 0xd00)
        result = await self.wait_sba()
        self.check('AXI-Lite full-word read response', (result & ERROR) >> 12, 2)
        await self.cfg_sba(clear=ERROR)
        await self.wr(CONTROL, 3)  # dmactive and ndmreset
        before = len(self.axi.transactions)
        result = await self.put(0xb00, 1)
        self.check('reset blocks SBA', (result & ERROR) >> 12, 7)
        self.check('reset inhibits AXI', len(self.axi.transactions), before)
        await self.wr(CONTROL, 1)
        await self.cfg_sba(clear=ERROR)
        self.sba_cov.sample(size=2, increment=0, readondata=0, error=7)

class _sba_busyerror(SbaBase):
    async def body(self):
        # Guaranteed longer than a DMI scan, without writing sbcs while busy.
        self.axi.delays['b'] = (6000, 6000)
        for kind in ('write_data', 'write_address', 'read_data'):
            await self.cfg_sba(clear=BUSYERROR)
            await self.bfm.dmi_write(SBADDRESS0, 0xc00)
            await self.bfm.dmi_write(SBDATA0, 1)
            if kind == 'write_data': await self.bfm.dmi_write(SBDATA0, 2)
            elif kind == 'write_address': await self.bfm.dmi_write(SBADDRESS0, 0xc04)
            else: await self.bfm.dmi_read(SBDATA0)
            result = await self.wait_sba()
            self.check('sbbusyerror '+kind, bool(result & BUSYERROR), True)
            self.sba_cov.sample(busyerror=kind)
            await self.cfg_sba(clear=BUSYERROR)
            self.check('sbbusyerror W1C', bool((await self.bfm.dmi_read(SBCS)) & BUSYERROR), False)
            self.sba_cov.sample(busyerror='clear')

class _sba_rand(SbaBase):
    async def body(self):
        # Each iteration issues at least one access. Cycle through all 12
        # configurations in a random order, including both read triggers.
        configs = [(s, i, d) for s in range(3) for i in (0, 1) for d in (0, 1)]
        for index in range(300 * self.cfg['scale']):
            if index % len(configs) == 0:
                self.rng.shuffle(configs)
            size, inc, rod = configs[index % len(configs)]
            roa = self.rng.randrange(2)
            mode = index % 12
            address = 0x2000 + self.rng.randrange(0, 128) * 4
            address += self.rng.randrange(4) if size == 0 else (self.rng.randrange(2) * 2 if size == 1 else 0)
            if mode == 1 and size:
                address += 1
            bus_error = mode in (2, 3)
            reset_error = mode == 4
            self.axi.error_ranges[:] = [(address & ~3, (address & ~3) + 4,
                                         self.rng.choice((2, 3)))] if bus_error else []
            await self.cfg_sba(size, inc, roa, rod, ERROR | BUSYERROR)
            self.sba.write_control(self.sba_config | ERROR | BUSYERROR)
            if reset_error:
                await self.wr(CONTROL, 3)
            before = len(self.axi.transactions)
            _, pending = self.sba.access(SBADDRESS0, True, address)
            await self.bfm.dmi_write(SBADDRESS0, address)
            # If read-on-address is disabled, writing data starts the access.
            data = self.rng.getrandbits(32)
            if not roa:
                _, pending = self.sba.access(SBDATA0, True, data)
                await self.bfm.dmi_write(SBDATA0, data)
            expected_error = 7 if reset_error else (3 if address & ((1 << size) - 1) else (2 if bus_error else 0))
            if reset_error:
                self.sba.error = 7
                self.sba.busy = False
                self.sba.pending = None
            elif pending:
                read_data = sum(self.axi.mem.get(address + j, 0) << (8*j) for j in range(1 << size))
                self.sba.complete(read_data, expected_error)
            result = await self.wait_sba()
            self.check('random SBA error', (result & ERROR) >> 12, expected_error)
            self.check('random SBA address', await self.bfm.dmi_read(SBADDRESS0), self.sba.address)
            self.check('random AXI count', len(self.axi.transactions) - before, int(not (reset_error or expected_error == 3)))
            if not reset_error and expected_error != 3:
                self.verify_tx(self.axi.transactions[-1], 'ar' if roa else 'aw', address, size, None if roa else data)
            if roa and not expected_error:
                expected, pending = self.sba.access(SBDATA0, False)
                self.check('random SBA read data', await self.bfm.dmi_read(SBDATA0), expected)
                if pending:
                    next_address = pending['address']
                    next_data = sum(self.axi.mem.get(next_address + j, 0) << (8*j)
                                    for j in range(1 << size))
                    self.sba.complete(next_data)
                    result = await self.wait_sba()
                    self.check('read-on-data error', result & ERROR, 0)
                    self.check('read-on-data AXI count', len(self.axi.transactions) - before, 2)
                    self.verify_tx(self.axi.transactions[-1], 'ar', next_address, size)
                    self.check('read-on-data increment', await self.bfm.dmi_read(SBADDRESS0), self.sba.address)
            self.sba_cov.sample(size=size, increment=inc, readondata=rod, error=expected_error)
            if reset_error:
                await self.wr(CONTROL, 1)
        # Issue consecutive data writes without polling between them. The
        # normal subordinate latency is shorter than a complete DMI scan.
        self.axi.error_ranges.clear()
        await self.cfg_sba(2, True, False, False, ERROR | BUSYERROR)
        address = 0x3000
        await self.bfm.dmi_write(SBADDRESS0, address)
        before = len(self.axi.transactions)
        values = [self.rng.getrandbits(32) for _ in range(4)]
        for value in values:
            await self.bfm.dmi_write(SBDATA0, value)
        self.check('back-to-back SBA error', (await self.wait_sba()) & (ERROR | BUSYERROR), 0)
        self.check('back-to-back transaction count', len(self.axi.transactions) - before, len(values))
        for offset, (tx, value) in enumerate(zip(self.axi.transactions[before:], values)):
            self.verify_tx(tx, 'aw', address + 4 * offset, 2, value)
        self.check('back-to-back increment', await self.bfm.dmi_read(SBADDRESS0), address + 4 * len(values))
        # Reset asserted after acceptance: dm.v completes the outstanding AXI
        # response; error 7 applies when starting an access under reset.
        for reset in ('system', 'ndmreset'):
            await self.cfg_sba(2, False, False, False, ERROR | BUSYERROR)
            self.axi.delays['b'] = (6000, 6000)
            address = 0x3100 + 4 * (reset == 'ndmreset')
            value = self.rng.getrandbits(32)
            await self.bfm.dmi_write(SBADDRESS0, address)
            before = len(self.axi.transactions)
            await self.bfm.dmi_write(SBDATA0, value)
            if reset == 'system':
                await FallingEdge(self.clk)
                self.dut.sys_rst_n.value = 0
                await self.cycles(20)
                await FallingEdge(self.clk)
                self.dut.sys_rst_n.value = 1
            else:
                await self.wr(CONTROL, 3)
                await self.wr(CONTROL, 1)
            self.check('reset during access status', (await self.wait_sba()) & (ERROR | BUSYERROR), 0)
            self.check('reset during access AXI count', len(self.axi.transactions) - before, 1)
            self.verify_tx(self.axi.transactions[-1], 'aw', address, 2, value)
            self.axi.delays['b'] = 3

class _sba_load_image(SbaBase):
    async def body(self):
        kb = int(os.getenv('PYDV_SBA_KB', '1'))
        if kb not in (1, 4, 16): raise ValueError('PYDV_SBA_KB must be 1, 4, or 16')
        values = [self.rng.getrandbits(32) for _ in range(kb * 256)]
        start, retries = float(get_sim_time(unit='ns')), self.bfm.retries
        await self.cfg_sba(inc=True)
        await self.bfm.dmi_write(SBADDRESS0, 0x1000)
        for i, value in enumerate(values):
            await self.bfm.dmi_write(SBDATA0, value)
            await self.wait_sba()
            if kb > 1 and (i + 1) % 256 == 0:
                self.dut._log.info('SBA image written %d/%d bytes', (i + 1) * 4, kb * 1024)
        await self.cfg_sba(inc=True, roa=True, rod=True)
        await self.bfm.dmi_write(SBADDRESS0, 0x1000)
        for i, value in enumerate(values):
            await self.wait_sba()
            if i == len(values)-1: await self.cfg_sba(inc=True)
            self.check('image word %d' % i, await self.bfm.dmi_read(SBDATA0), value)
            if kb > 1 and (i + 1) % 256 == 0:
                self.dut._log.info('SBA image checked %d/%d bytes', (i + 1) * 4, kb * 1024)
        elapsed = float(get_sim_time(unit='ns')) - start
        self.dut._log.info('SBA image %d bytes: %.6f bytes/TCK, DMI retries=%d', kb*1024,
                           kb*1024 * self.bfm.period / elapsed, self.bfm.retries-retries)


# pytest.skip is the cocotb 2.1 runtime skip mechanism.
import pytest
from pyuvm import uvm_root

async def _run_sba(cls):
    if SBA_SKIP:
        pytest.skip("SBA AXI port prefix %s is absent" % SBA_PREFIX)
    await uvm_root().run_test(cls)

@cocotb.test()
async def sba_rw_32(dut):
    await _run_sba(_sba_rw_32)

@cocotb.test()
async def sba_autoincrement(dut):
    await _run_sba(_sba_autoincrement)

@cocotb.test()
async def sba_readonaddr(dut):
    await _run_sba(_sba_readonaddr)

@cocotb.test()
async def sba_errors(dut):
    await _run_sba(_sba_errors)

@cocotb.test()
async def sba_busyerror(dut):
    await _run_sba(_sba_busyerror)

@cocotb.test()
async def sba_rand(dut):
    await _run_sba(_sba_rand)

@cocotb.test()
async def sba_load_image(dut):
    await _run_sba(_sba_load_image)

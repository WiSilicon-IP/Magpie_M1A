# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""SYSCTL register and bus-error model."""
import cocotb
import os
import pyuvm
from cocotb.triggers import FallingEdge, RisingEdge, ReadOnly
from magpie_dv import MagpieTest, Covergroup


class SysctlModel:
    def __init__(self, ls=0, ecc=0, rev="v1.3b"):
        self.ls, self.ecc, self.rev = ls, ecc, rev
        self.wfi, self.major, self.lock, self.dbg = 0, 1, 0, 0
        self.ce = self.ue = self.src = self.eaddr = self.cnt = self.inject = self.eie = 0
        self.valid = self.overflow = self.write = self.fetch = self.resp = self.addr = self.ie = 0

    def step(self, d):
        wr = int(d.psel.value) and int(d.penable.value) and int(d.pwrite.value) and int(d.pclken.value)
        idx = int(d.paddr.value) & 0xffc
        data = int(d.pwdata.value) if int(d.pstrb.value) & 1 else 0
        clear_v = wr and idx == 4 and data & 1
        clear_o = wr and idx == 4 and data & 8
        strb = int(d.pstrb.value)
        raw = int(d.pwdata.value)
        if wr and idx == 0x10 and strb & 1:
            self.wfi = raw & 1
        if wr and idx == 0x14 and not self.lock:
            if strb & 1: self.major, self.dbg = raw & 1, (raw >> 4) & 1   # MAJOR_RST_EN, DBG_IS_ERR
            if strb & 8: self.lock = (raw >> 31) & 1
        if self.ecc:
            if wr and idx == 0x20 and strb & 1:
                if raw & 1: self.ce = 0
                if raw & 2: self.ue = 0
            clear_count = wr and idx == 0x28
            if wr and idx == 0x2c and not self.lock:     # SAFETY_CTRL.LOCK freezes ECC_CTRL (HSR-SYS-03)
                if strb & 1: self.inject = raw & 3
                if strb & 2: self.eie = (raw >> 8) & 1
            ce, ue = int(d.ecc_ce_i.value), int(d.ecc_ue_i.value)
            if ce or ue:
                self.src = int(d.ecc_src_sram_i.value)
                self.eaddr = int(d.ecc_addr_i.value)
            if ce:
                self.ce = 1
            if ue: self.ue = 1
            if clear_count:
                if self.rev == 'v1.3b':
                    # SOC-ERRATA-0010 (v1.3b RTL): the increment of the OLD count wins over the
                    # clear unless the counter is already saturated, in which case the clear wins.
                    self.cnt = self.cnt + 1 if (ce and self.cnt != 65535) else 0
                else:
                    self.cnt = int(bool(ce))
            elif ce:
                self.cnt = min(self.cnt + 1, 65535)
        if wr and idx == 12 and int(d.pstrb.value) & 1:
            self.ie = data & 1
        if clear_o:
            self.overflow = 0
        multi = int(d.berr_multi_i.value) if hasattr(d, 'berr_multi_i') else 0
        if int(d.berr_i.value) and multi:
            # v1.3a: several bus errors in one cycle -> one captured, the rest lost
            self.overflow = 1
        if int(d.berr_i.value):
            if self.valid and not clear_v:
                self.overflow = 1
            else:
                self.valid = 1
                self.addr = int(d.berr_addr_i.value)
                self.write = int(d.berr_write_i.value)
                self.fetch = int(d.berr_fetch_i.value)
                self.resp = int(d.berr_resp_i.value)
        elif clear_v:
            self.valid = 0

    def stat(self):
        return self.valid | self.write << 1 | self.fetch << 2 | self.overflow << 3 | self.resp << 4


class SysctlBase(MagpieTest):
    SPEC = 'dv/common/pydv/tb/soc_sysctl/soc_sysctl_regs.yaml'

    def build_model(self):
        self.ls = int(os.getenv("PYDV_SYSCTL_LOCKSTEP", "0"))
        self.ecc = int(os.getenv("PYDV_SYSCTL_ECC", "0"))
        self.rev = os.getenv("PYDV_SYSCTL_REV", "v1.3b")
        if self.rev not in ("v1.3b", "v1.3c"):
            raise ValueError("PYDV_SYSCTL_REV must be v1.3b or v1.3c")
        if self.rev == "v1.3b":
            self.dut._log.info("ERRATA SOC-ERRATA-0010 expected")
        self.model = SysctlModel(self.ls, self.ecc, self.rev)
        self.safety_cg = Covergroup('sysctl.safety_%d%d' % (self.ls, self.ecc), 'Safety activity in this product configuration')
        self.safety_cg.point('control', {x: x for x in ('write', 'locked_write', 'reset')})
        # SOC-ERRATA-0011 (b): absent features have their status inputs tied 0 at the SoC top,
        # so flag values / ECC activity of an absent feature are unreachable: no bins for them.
        reach = [x for x in range(4) if not (x & 1 and not self.ls) and not (x & 2 and not self.ecc)]
        self.safety_cg.point('flags', {str(x): x for x in reach})
        self.safety_cg.point('pulse', {str(x): x for x in range(4)})
        if self.ecc:
            self.safety_cg.point('ecc_event', {x: x for x in ('ce', 'ue', 'both')})
            self.safety_cg.point('count_clear', {'ordinary': 'ordinary', 'collision': 'collision'})
            self.safety_cg.point('source', {'rom': 0, 'sram': 1})
            self.safety_cg.cross('event_x_source', ['ecc_event', 'source'])
        self.cg = Covergroup('sysctl.events', 'Error capture and interrupt behavior')
        self.cg.point('kind', {'read': 0, 'write': 1, 'fetch': 2})
        self.cg.point('resp', {'slverr': 2, 'decerr': 3})
        self.cg.cross('kind_x_resp', ['kind', 'resp'])
        self.cg.point('event', {x: x for x in ('capture', 'overflow', 'clear', 'clear_and_capture', 'irq_on', 'irq_off')})
        self.cg.point('cause', {str(x): x for x in range(16)})
        self.cg.point('strobe', {'low': 1, 'other': 0})
        self.cg.point('prior_valid', {'empty': 0, 'occupied': 1})
        self.cg.point('interrupt_enable', {'disabled': 0, 'enabled': 1})
        self.cg.cross('capture_state_x_enable', ['prior_valid', 'interrupt_enable'])
        if hasattr(self.dut, 'berr_multi_i'):
            self.cg.point('multi', {'single': 0, 'multiple': 1})

    def connect_model(self):
        self.ral.read_hooks['RST_CAUSE'] = lambda r, i: (int(self.dut.rst_cause_i.value), 15)
        for name, addr in [('WFI_CG_EN', 0x10), ('SAFETY_CTRL', 0x14), ('SAFETY_STAT', 0x18), ('LOCKSTEP_TEST', 0x1c), ('ECC_STAT', 0x20), ('ECC_ADDR', 0x24), ('ECC_CNT', 0x28), ('ECC_CTRL', 0x2c)]:
            self.ral.read_hooks[name] = lambda r, i, a=addr: (self.expected(a), 0xffffffff)
        if hasattr(self.dut, 'wdt_cause_i'):
            self.ral.read_hooks['WDT_CAUSE'] = lambda r, i: (int(self.dut.wdt_cause_i.value), 0x1f)
        self.ral.read_hooks['BERR_STAT'] = lambda r, i: (self.model.stat(), 0x3f)
        self.ral.read_hooks['BERR_IE'] = lambda r, i: (self.model.ie, 1)
        self.ral.read_hooks['BERR_ADDR'] = lambda r, i: (self.model.addr, 0xffffffff)

    def drive_defaults(self):
        for n in ('rst_cause_i', 'berr_i', 'berr_addr_i', 'berr_write_i', 'berr_fetch_i', 'berr_resp_i', 'safety_flags_i', 'lockstep_cmp_en_i', 'ecc_ce_i', 'ecc_ue_i', 'ecc_src_sram_i', 'ecc_addr_i'):
            getattr(self.dut, n).value = 0
        self.dut.has_lockstep_i.value = self.ls
        self.dut.has_ecc_i.value = self.ecc
        if hasattr(self.dut, 'berr_multi_i'):
            self.dut.berr_multi_i.value = 0
        # Inputs added after v1.0 (NMI, scrubber, precise bus errors, system flags, WDT cause): the
        # model does not exercise them, so they are tied to 0 instead of floating (read X).
        for n in ('has_nmi_i', 'has_scrub_i', 'has_buserr_i', 'sys_flags_i', 'wdt_cause_i', 'scrub_pass_i',
                  'lockstep_cmp_en_i'):
            if hasattr(self.dut, n):
                getattr(self.dut, n).value = 0

    async def post_reset(self):
        cocotb.start_soon(self.checker())

    def expected(self, addr):
        d, m = self.dut, self.model
        flags = int(d.safety_flags_i.value) & (self.ls | (self.ecc << 1))
        return {0: int(d.rst_cause_i.value), 4: m.stat(), 8: m.addr, 12: m.ie,
                0x10: m.wfi, 0x14: m.major | m.dbg << 4 | m.lock << 31,
                0x18: flags | ((int(d.lockstep_cmp_en_i.value) & self.ls) << 8) | (self.ls << 9) | (self.ecc << 10),
                0x1c: 0, 0x20: m.ce | m.ue << 1 | m.src << 2,
                0x24: m.eaddr, 0x28: m.cnt, 0x2c: (0 if m.lock else m.inject) | m.eie << 8,
                0x58: int(d.wdt_cause_i.value) if hasattr(d, 'wdt_cause_i') else 0,
                0xffc: 0x53590101}.get(addr, 0)

    def check_read_output(self):
        d = self.dut
        addr = int(d.paddr.value) & 0xffc
        if not (int(d.psel.value) and int(d.penable.value) and not int(d.pwrite.value) and int(d.pclken.value)):
            return
        expected = self.expected(addr)
        if os.getenv('PYDV_SYSCTL_INJECT_CHECKER_FAULT') == '1': expected ^= 1
        if int(d.prdata.value) != expected:
            self.sb._err('SYSCTL read mismatch at %#x: got %#x expected %#x' % (addr, int(d.prdata.value), expected))

    async def checker(self):
        d = self.dut
        while True:
            await FallingEdge(self.clk)
            await ReadOnly()
            if not int(d.presetn.value):
                self.model.__init__(self.ls, self.ecc, self.rev)
            wr = int(d.psel.value) and int(d.penable.value) and int(d.pwrite.value) and int(d.pclken.value)
            clr = (int(d.pwdata.value) & 15) if wr and (int(d.paddr.value) & 0xffc) == 0 and int(d.pstrb.value) & 1 else 0
            self.check_read_output()
            if not int(d.presetn.value): self.safety_cg.sample(control='reset')
            addr = int(d.paddr.value) & 0xffc
            if wr and addr == 0x14: self.safety_cg.sample(control='locked_write' if self.model.lock else 'write')
            if wr and addr == 0x18 and int(d.pstrb.value) & 1: self.safety_cg.sample(flags=int(d.pwdata.value) & 3)
            if wr and addr == 0x1c and int(d.pstrb.value) & 1: self.safety_cg.sample(pulse=int(d.pwdata.value) & 3)
            ce, ue = int(d.ecc_ce_i.value), int(d.ecc_ue_i.value)
            if ce or ue:
                self.safety_cg.sample(ecc_event='both' if ce and ue else ('ce' if ce else 'ue'), source=int(d.ecc_src_sram_i.value))
            if self.ecc and wr and addr == 0x28:
                self.safety_cg.sample(count_clear='collision' if ce else 'ordinary')
            data = int(d.pwdata.value) if wr and int(d.pstrb.value) & 1 else 0
            pw, ps = int(d.pwdata.value), int(d.pstrb.value)
            flag_clr = (((pw >> 24) & 0xff if ps & 8 else 0) << 8 | (pw & 0xff if ps & 1 else 0)) if wr and addr == 0x18 else 0
            sys_clr = ((pw >> 16) & 7 if ps & 4 else 0) if wr and addr == 0x18 else 0
            if hasattr(d, 'sys_flags_clr_o') and int(d.sys_flags_clr_o.value) != sys_clr:
                self.sb._err('sys_flags_clr_o strobe mismatch')
            for name, expected in [('safety_flags_clr_o', flag_clr), ('lockstep_selftest_o', (data & 1) if addr == 0x1c else 0), ('lockstep_err_clr_o', ((data >> 1) & 1) if addr == 0x1c else 0)]:
                if int(getattr(d, name).value) != expected:
                    self.sb._err('%s strobe mismatch' % name)
            if int(d.pready.value) != 1 or int(d.pslverr.value) != 0:
                self.sb._err('SYSCTL APB response outputs mismatch')
            if int(d.rst_cause_clr_o.value) != clr:
                self.sb._err('reset cause clear strobe mismatch')
            await RisingEdge(self.clk)
            if int(d.presetn.value):
                self.model.step(d)
            else:
                self.model.__init__(self.ls, self.ecc, self.rev)
            await ReadOnly()
            if int(d.wfi_cg_en_o.value) != self.model.wfi: self.sb._err('WFI output mismatch')
            if int(d.major_rst_en_o.value) != self.model.major: self.sb._err('major reset output mismatch')
            if int(d.ecc_inject_o.value) != (0 if self.model.lock else self.model.inject): self.sb._err('ECC injection output mismatch')
            if int(d.irq_o.value) != bool((self.model.valid and self.model.ie) or (self.model.ce and self.model.eie)):
                self.sb._err('interrupt output mismatch')

    async def event(self, kind, resp, addr):
        await FallingEdge(self.clk)
        d = self.dut
        d.berr_addr_i.value = addr
        d.berr_write_i.value = kind == 1
        d.berr_fetch_i.value = kind == 2
        d.berr_resp_i.value = resp
        d.berr_i.value = 1
        multi = 0
        if hasattr(d, 'berr_multi_i'):
            multi = 1 if self.rng.random() < 0.25 else 0
            d.berr_multi_i.value = multi
            self.cg.sample(multi=multi)
        self.cg.sample(kind=kind, resp=resp, event='overflow' if self.model.valid else 'capture',
                       prior_valid=self.model.valid, interrupt_enable=self.model.ie)
        await FallingEdge(self.clk)
        d.berr_i.value = 0
        d.berr_resp_i.value = 0
        if hasattr(d, 'berr_multi_i'):
            d.berr_multi_i.value = 0

    async def clear_and_capture(self):
        # Drive a complete APB write directly so the error coincides with its
        # enabled access edge, including when the shared PCLKEN is stalled.
        d = self.dut
        await FallingEdge(self.clk)
        d.psel.value = 1
        d.penable.value = 0
        d.pwrite.value = 1
        d.paddr.value = 4
        d.pwdata.value = 1
        d.pstrb.value = 1
        await FallingEdge(self.clk)
        while not int(d.pclken.value):
            await FallingEdge(self.clk)
        # An enabled setup edge must precede access.
        await FallingEdge(self.clk)
        while not int(d.pclken.value):
            await FallingEdge(self.clk)
        d.penable.value = 1
        d.berr_addr_i.value = 0x87654320
        d.berr_write_i.value = 1
        d.berr_fetch_i.value = 0
        d.berr_resp_i.value = 3
        d.berr_i.value = 1
        await FallingEdge(self.clk)
        d.psel.value = 0
        d.penable.value = 0
        d.berr_i.value = 0
        self.cg.sample(event='clear_and_capture')

    async def check_state(self):
        await self.ral.read('BERR_STAT')
        await self.ral.read('BERR_ADDR')

    async def clear_count_with_ce(self):
        """An ECC correction overlaps the accepting edge of a count clear."""
        d = self.dut
        await FallingEdge(self.clk)
        d.psel.value, d.penable.value, d.pwrite.value = 1, 0, 1
        d.paddr.value, d.pwdata.value, d.pstrb.value = 0x28, 0, 0
        while True:
            enabled = int(d.pclken.value)
            await FallingEdge(self.clk)
            if enabled:
                break
        d.penable.value = 1
        d.ecc_ce_i.value = self.ecc
        while True:
            enabled = int(d.pclken.value)
            await FallingEdge(self.clk)
            if enabled:
                break
        d.psel.value, d.penable.value, d.ecc_ce_i.value = 0, 0, 0

    async def clear(self, data=9):
        await self.ral.write('BERR_STAT', data)
        self.cg.sample(event='clear')


@pyuvm.test()
class sysctl_regs(SysctlBase):
    async def body(self):
        await self.reg_reset_check()
        await self.reg_bitbash(exclude=('SAFETY_CTRL', 'SAFETY_STAT', 'LOCKSTEP_TEST', 'ECC_STAT', 'ECC_ADDR', 'ECC_CNT', 'ECC_CTRL'))
        await self.reg_strobe_check(exclude=('SAFETY_CTRL', 'SAFETY_STAT', 'LOCKSTEP_TEST', 'ECC_STAT', 'ECC_ADDR', 'ECC_CNT', 'ECC_CTRL'))
        await self.unmapped_check()
        await self.ral.write('RST_CAUSE', 0)
        await self.ral.write('BERR_STAT', 9)
        await self.reg_reset_check()


@pyuvm.test()
class sysctl_rst_cause(SysctlBase):
    async def body(self):
        for cause in range(16):
            await FallingEdge(self.clk)
            self.dut.rst_cause_i.value = cause
            self.cg.sample(cause=cause)
            await self.ral.read('RST_CAUSE')
            for strb in (1, 2):
                self.cg.sample(strobe=int(bool(strb & 1)))
                await self.ral.write('RST_CAUSE', cause, strb)
        await FallingEdge(self.clk)
        self.dut.rst_cause_i.value = 0
        await self.ral.read('RST_CAUSE')


@pyuvm.test()
class sysctl_berr_capture(SysctlBase):
    async def body(self):
        for kind in range(3):
            for resp in (2, 3):
                await self.event(kind, resp, self.rng.getrandbits(32))
                await self.check_state()
                await self.clear()


@pyuvm.test()
class sysctl_berr_overflow(SysctlBase):
    async def body(self):
        await self.event(0, 2, 0x1234)
        await self.event(1, 3, 0x5678)
        await self.check_state()
        await self.clear(8)
        await self.check_state()
        await self.clear_and_capture()
        await self.check_state()
        await self.clear(1)
        await self.check_state()


@pyuvm.test()
class sysctl_irq(SysctlBase):
    async def body(self):
        await self.event(0, 2, 0x42)
        await self.ral.write('BERR_IE', 1)
        self.cg.sample(event='irq_on')
        await self.check_state()
        await self.ral.write('BERR_IE', 0)
        self.cg.sample(event='irq_off')
        await self.ral.write('BERR_IE', 1)
        await self.clear()
        await self.check_state()
        # Exercise both first capture and overflow with each interrupt setting.
        for enabled in (0, 1):
            await self.clear()
            await self.ral.write('BERR_IE', enabled)
            await self.event(0, 2, 0x100)
            await self.event(1, 3, 0x104)
        # Reset an occupied, interrupting capture, then prove it can capture again.
        await FallingEdge(self.clk)
        self.rstn.value = 0
        await self.cycles(3)
        self.rstn.value = 1
        self.ral.reset()
        await self.cycles(2)
        await self.check_state()
        await self.event(2, 2, 0xabc)
        await self.check_state()


@pyuvm.test()
class sysctl_rand(SysctlBase):
    async def body(self):
        for _ in range(50 * self.cfg['scale']):
            op = self.rng.randrange(4)
            if op == 0:
                await self.event(self.rng.randrange(3), self.rng.choice((2, 3)), self.rng.getrandbits(32))
            elif op == 1:
                await self.clear(self.rng.choice((1, 8, 9)))
            elif op == 2:
                await self.ral.write('BERR_IE', self.rng.randrange(2))
            else:
                await self.check_state()
        await self.check_state()


@pyuvm.test()
class sysctl_safety_ctrl(SysctlBase):
    async def body(self):
        for val, strobe in [(0, 1), (1, 2), (1, 1), (0x80000000, 8), (0, 1), (0, 8)]:
            await self.ral.write('SAFETY_CTRL', val, strobe)
            await self.ral.read('SAFETY_CTRL')
        await FallingEdge(self.clk)
        self.rstn.value = 0
        await self.cycles(3)
        self.rstn.value = 1
        self.ral.reset()
        await self.cycles(2)
        await self.ral.read('SAFETY_CTRL')
        await self.ral.write('SAFETY_CTRL', 0, 1)
        await self.ral.read('SAFETY_CTRL')


@pyuvm.test()
class sysctl_safety_stat(SysctlBase):
    async def body(self):
        for flags in range(4):
            for cmp in range(2):
                await FallingEdge(self.clk)
                self.dut.safety_flags_i.value = flags & (self.ls | (self.ecc << 1))
                self.dut.lockstep_cmp_en_i.value = cmp & self.ls
                await self.ral.read('SAFETY_STAT')
                for strobe in (0, 1, 2):
                    await self.ral.write('SAFETY_STAT', flags, strobe)


@pyuvm.test()
class sysctl_wdt_cause(SysctlBase):
    """0x058 WDT_CAUSE mirrors apb_wdt wdt_cause_o[4:0]; read-only, writes ignored."""
    async def body(self):
        for value in (0, 1, 2, 4, 8, 16, 0x1f, 0x15):
            await FallingEdge(self.clk)
            self.dut.wdt_cause_i.value = value
            await self.ral.read('WDT_CAUSE')
            await self.ral.write('WDT_CAUSE', 0x1f ^ value, 1)
            await self.ral.read('WDT_CAUSE')


@pyuvm.test()
class sysctl_lockstep_test(SysctlBase):
    async def body(self):
        for value in range(4):
            for strobe in (0, 1, 2):
                await self.ral.write('LOCKSTEP_TEST', value, strobe)
        await self.ral.read('LOCKSTEP_TEST')


@pyuvm.test()
class sysctl_ecc(SysctlBase):
    async def body(self):
        for value in (0, 1, 2, 3, 0x100, 0x103):
            await self.ral.write('ECC_CTRL', value)
            await self.ral.read('ECC_CTRL')
        for ce, ue, src in ((1, 0, 0), (1, 0, 1), (0, 1, 0),
                            (0, 1, 1), (1, 1, 0), (1, 1, 1)):
            await FallingEdge(self.clk)
            self.dut.ecc_ce_i.value = ce & self.ecc
            self.dut.ecc_ue_i.value = ue & self.ecc
            self.dut.ecc_src_sram_i.value = src & self.ecc
            self.dut.ecc_addr_i.value = self.rng.getrandbits(32) if self.ecc else 0
            await FallingEdge(self.clk)
            self.dut.ecc_ce_i.value = 0
            self.dut.ecc_ue_i.value = 0
            for reg in ('ECC_STAT', 'ECC_ADDR', 'ECC_CNT'):
                await self.ral.read(reg)
            await self.ral.write('ECC_STAT', 3)
        await self.clear_count_with_ce()
        await self.ral.read('ECC_CNT')
        # Restore the state so the saturation check remains independent.
        await self.ral.write('ECC_CNT', 0, 0)
        if self.ecc:
            await FallingEdge(self.clk)
            self.dut.ecc_ce_i.value = 1
            await self.cycles(65537)
            self.dut.ecc_ce_i.value = 0
            await self.ral.read('ECC_CNT')
            # SOC-ERRATA-0010 boundary: clear + CE while saturated (v1.3b RTL: clear wins -> 0)
            await self.clear_count_with_ce()
            await self.ral.read('ECC_CNT')
        await self.ral.write('ECC_CNT', 0, 0)
        await self.ral.read('ECC_CNT')
        await self.ral.write('ECC_CTRL', 0)
        await self.ral.read('ECC_CTRL')


@pyuvm.test()
class sysctl_safety_rand(SysctlBase):
    async def body(self):
        regs = ('WFI_CG_EN', 'SAFETY_CTRL', 'SAFETY_STAT', 'LOCKSTEP_TEST', 'ECC_STAT', 'ECC_CNT', 'ECC_CTRL')
        for _ in range(60 * self.cfg['scale']):
            reg = self.rng.choice(regs)
            await self.ral.write(reg, self.rng.getrandbits(32), self.rng.randrange(16))
            await self.ral.read(reg)

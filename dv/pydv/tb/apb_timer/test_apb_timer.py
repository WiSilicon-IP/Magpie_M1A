# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Cycle-level dual timer reference and APB tests."""
import os
import cocotb
import pyuvm
from cocotb.triggers import FallingEdge, RisingEdge, ReadOnly
from magpie_dv import MagpieTest, Covergroup

M = 0xffffffff

def mask(s):
    return sum(255 << (8*i) for i in range(4) if s & (1 << i))

class TimerModel:
    def __init__(self, t):
        self.t = t
        self.ch = [dict(load=0, value=0, ctrl=0, status=0, pc=0) for _ in range(2)]
        self.pending = []

    def write(self, reg, it):
        self.pending.append((reg.name, it.data, mask(it.strb)))

    def edge(self, halt):
        for i, c in enumerate(self.ch):
            writes = [(n, d, b) for n, d, b in self.pending if n.endswith(str(i))]
            loadwr = next(((d,b) for n,d,b in writes if n.startswith('CH_LOAD')), None)
            ctrlwr = next(((d,b) for n,d,b in writes if n.startswith('CH_CTRL')), None)
            clear = next((d & b & 1 for n,d,b in writes if n.startswith('CH_IS')), 0)
            ctrl, v, pc = c['ctrl'], c['value'], c['pc']
            en, mode, presc = ctrl & 1, (ctrl >> 1) & 3, (ctrl >> 8) & 255
            tick = en and not halt and pc == presc
            exp = tick and v == 0
            c['status'] = (c['status'] & ~clear) | bool(exp)
            if loadwr:
                d,b = loadwr
                c['load'] = (c['load'] & ~b) | (d & b)
                c['value'] = c['load']
                c['pc'] = 0
            else:
                if not en: c['pc'] = 0
                elif not halt: c['pc'] = 0 if tick else (pc + 1) & 255
                if tick:
                    c['value'] = (v - 1) & M if v else (M if mode == 2 else 0 if mode == 1 else c['load'])
            if ctrlwr:
                d,b = ctrlwr
                c['ctrl'] = ((ctrl & ~b) | (d & b)) & 0xff0f
            elif exp and mode == 1:
                c['ctrl'] &= ~1
            if exp:
                self.t.cg.sample(channel=i, mode=mode, ie=int(bool(ctrl & 8)))
        self.pending.clear()

class TimerBase(MagpieTest):
    SPEC = 'ip/periph/apb_timer/regs/apb_timer.yaml'
    def build_model(self):
        self.model = TimerModel(self)
        self.cg = Covergroup('timer.expiry', 'Expiry mode by channel')
        self.cg.point('channel', {'ch0': 0, 'ch1': 1})
        self.cg.point('mode', {'periodic': 0, 'oneshot': 1, 'freerun': 2, 'reserved': 3})
        self.cg.point('ie', {'masked': 0, 'enabled': 1})
        self.cg.cross('channel_mode', ['channel','mode'])
        self.cg.cross('mode_ie', ['mode','ie'])
        self.cg2 = Covergroup('timer.behavior', 'Prescaler and operations')
        self.cg2.point('presc', {'zero': 0, 'one': 1, 'max': 255})
        self.cg2.point('operation', {x:x for x in ('reload_running','halt','resume','w1c','irq_masked','irq_enabled')})
    def connect_model(self):
        for i in range(2):
            for kind in ('LOAD','CTRL','IS'):
                self.ral.write_hooks[f'CH_{kind}{i}'] = self.model.write
            for kind, key, m in [('VALUE','value',M),('CTRL','ctrl',0xff0f),('IS','status',1)]:
                self.ral.read_hooks[f'CH_{kind}{i}'] = lambda r,it,i=i,key=key,m=m: (self.model.ch[i][key],m)
    def drive_defaults(self): self.dut.dbg_halt_i.value = 0
    async def post_reset(self):
        cocotb.start_soon(self.checker())
        cocotb.start_soon(self.apb_timing())
    async def apb_timing(self):
        names = ('psel', 'penable', 'pwrite', 'paddr', 'pwdata', 'pstrb', 'pprot')
        while True:
            await FallingEdge(self.clk); await ReadOnly()
            before = tuple(int(getattr(self.dut, n).value) for n in names)
            await RisingEdge(self.clk); await ReadOnly()
            after = tuple(int(getattr(self.dut, n).value) for n in names)
            if before != after: self.sb._err(f'APB controls changed before sampling edge: {before} -> {after}')
    async def checker(self):
        while True:
            await RisingEdge(self.clk); await ReadOnly()
            self.model.edge(int(self.dut.dbg_halt_i.value))
            irq = int(any(c['status'] and (c['ctrl'] & 8) for c in self.model.ch))
            if os.environ.get('PYDV_CHECKER_SELFTEST') == '1': irq ^= 1
            if int(self.dut.irq_o.value) != irq: self.sb._err(f'irq expected {irq}')
            if int(self.dut.pready.value) != 1: self.sb._err('APB PREADY must be high')
            addr = int(self.dut.paddr.value)
            err = int(bool(int(self.dut.psel.value) and int(self.dut.penable.value) and (addr & ~3) not in self.ral.by_off))
            if int(self.dut.pslverr.value) != err: self.sb._err(f'APB PSLVERR expected {err} at {addr:#x}')
    async def configure(self, i, mode, load=4, presc=0, ie=1):
        await self.ral.write(f'CH_CTRL{i}',0)
        await self.ral.write(f'CH_LOAD{i}',load)
        await self.ral.write(f'CH_IS{i}',1)
        await self.ral.write(f'CH_CTRL{i}', (presc<<8)|(ie<<3)|(mode<<1)|1)
        self.cg2.sample(presc=presc)
    async def reads(self):
        for i in range(2):
            for k in ('LOAD','VALUE','CTRL','IS'): await self.ral.read(f'CH_{k}{i}')

@pyuvm.test()
class timer_regs(TimerBase):
    async def body(self):
        await self.reg_reset_check(); await self.unmapped_check(8)
        await self.ral.write('CH_LOAD0',100)
        await self.ral.write('CH_LOAD0',0,2)
        await self.ral.read('CH_VALUE0')
        for i in range(2):
            await self.ral.write(f'CH_LOAD{i}',20); await self.ral.read(f'CH_LOAD{i}')
            await self.ral.write(f'CH_CTRL{i}',0x1208); await self.ral.read(f'CH_CTRL{i}')
            await self.ral.write(f'CH_CTRL{i}',0)

class Modes(TimerBase):
    MODE = 0
    async def body(self):
        for i in range(2):
            await self.configure(i,self.MODE,4)
            await self.cycles(20); await self.reads()
            await self.ral.write(f'CH_CTRL{i}',0); await self.ral.write(f'CH_IS{i}',1)

@pyuvm.test()
class timer_periodic(Modes): MODE = 0
@pyuvm.test()
class timer_oneshot(Modes): MODE = 1
@pyuvm.test()
class timer_freerun(Modes): MODE = 2
@pyuvm.test()
class timer_prescaler(TimerBase):
    async def body(self):
        for p in (0,1,255):
            await self.configure(0,0,0,p)
            await self.cycles((p+1)*2); await self.reads()
        # Exercise both directions of each prescaler bit on both channels.
        for i in range(2):
            await self.ral.write(f'CH_CTRL{i}', 0xff00)
            await self.ral.read(f'CH_CTRL{i}')
            await self.ral.write(f'CH_CTRL{i}', 0)
            await self.ral.read(f'CH_CTRL{i}')
@pyuvm.test()
class timer_load_while_running(TimerBase):
    async def body(self):
        await self.configure(0,0,30,1); await self.cycles(5)
        await self.ral.write('CH_LOAD0',12); self.cg2.sample(operation='reload_running')
        await self.reads()
@pyuvm.test()
class timer_dbg_halt(TimerBase):
    async def body(self):
        await self.configure(0,0,40); self.dut.dbg_halt_i.value=1
        self.cg2.sample(operation='halt'); await self.cycles(20); await self.reads()
        self.dut.dbg_halt_i.value=0; self.cg2.sample(operation='resume'); await self.cycles(10); await self.reads()
@pyuvm.test()
class timer_irq(TimerBase):
    async def body(self):
        await self.configure(0,0,2,0,0); await self.cycles(10); self.cg2.sample(operation='irq_masked')
        await self.ral.write('CH_CTRL0',8); self.cg2.sample(operation='irq_enabled'); await self.reads()
        await self.ral.write('CH_IS0',1); self.cg2.sample(operation='w1c'); await self.reads()
@pyuvm.test()
class timer_rand(TimerBase):
    async def body(self):
        for mode in range(4):
            await self.configure(0, mode, 0, 0, 0)
            await self.cycles(3)
            await self.ral.write('CH_CTRL0', 0)
        for i in range(2): await self.configure(i,3,3)
        await self.cycles(20)
        for _ in range(40*self.cfg['scale']):
            i=self.rng.randrange(2); op=self.rng.randrange(4)
            if op==0: await self.ral.write(f'CH_LOAD{i}', self.rng.randrange(1,50))
            elif op==1: await self.ral.write(f'CH_CTRL{i}', (self.rng.randrange(4)<<1)|self.rng.randrange(16)&9|(self.rng.randrange(4)<<8))
            elif op==2: await self.ral.write(f'CH_IS{i}',1)
            else: await self.ral.read(f'CH_VALUE{i}')
        await self.reads()

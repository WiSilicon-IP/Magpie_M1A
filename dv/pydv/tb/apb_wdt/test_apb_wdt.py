# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Watchdog register boundary and two-stage timeout verification."""
import os
import cocotb
import pyuvm
from cocotb.triggers import FallingEdge, RisingEdge, ReadOnly
from magpie_dv import MagpieTest, Covergroup

M=0xffffffff
FEED=0xfeedc0de
UNLOCK=0xc0de5afe

def mask(s): return sum(255 << (8*i) for i in range(4) if s & (1<<i))

class WatchdogModel:
    def __init__(self,t):
        self.t=t; self.load=M; self.value=M; self.ctrl=0; self.status=0
        self.locked=0; self.pc=0; self.reset_count=0; self.pending=[]
        self.width=int(os.environ.get('PYDV_RST_CYCLES','16'))
    def write(self,r,it): self.pending.append((r.name,it.data,mask(it.strb),it.strb))
    def edge(self,halt):
        w={n:(d,b,s) for n,d,b,s in self.pending}
        ctrl=self.ctrl; en=ctrl&1; presc=(ctrl>>8)&255
        tick=en and not halt and self.pc==presc
        expiry=tick and self.value==0
        feed='FEED' in w and (w['FEED'][0]&w['FEED'][1])==FEED
        bad='FEED' in w and not feed
        clear=(w['IS'][0]&w['IS'][1]&3) if 'IS' in w else 0
        second=bool(self.status&1)
        fire=expiry and second and (ctrl&4)
        self.status=(self.status&~clear) | (2 if bad else 0) | (1 if expiry and not (self.status&1) else 0)
        self.reset_count=self.width if fire else max(0,self.reset_count-1)
        if not en or feed: self.pc=0; self.value=self.load
        else:
            if not halt: self.pc=0 if tick else (self.pc+1)&255
            if tick: self.value=self.load if self.value==0 else self.value-1
        if not self.locked:
            if 'LOAD' in w:
                d,b,_=w['LOAD']; self.load=(self.load&~b)|(d&b)
            if 'CTRL' in w:
                d,b,_=w['CTRL']; self.ctrl=((self.ctrl&~b)|(d&b))&0xff07
        if 'LOCK' in w:
            d,b,s=w['LOCK']; self.locked=int(not (s==15 and d==UNLOCK))
        if expiry: self.t.cg.sample(stage='second' if second else 'first', rsten=int(bool(ctrl&4)), ie=int(bool(ctrl&2)))
        self.pending.clear()

class WdtBase(MagpieTest):
    SPEC='ip/periph/apb_wdt/regs/apb_wdt.yaml'
    def build_model(self):
        self.model=WatchdogModel(self)
        self.cg=Covergroup('wdt.timeout','Timeout stages and reset enable')
        self.cg.point('stage',{'first':'first','second':'second'})
        self.cg.point('rsten',{'off':0,'on':1})
        self.cg.point('ie',{'masked':0,'enabled':1})
        self.cg.cross('stage_rsten',['stage','rsten'])
        self.cg.cross('stage_ie',['stage','ie'])
        self.cg2=Covergroup('wdt.behavior','Watchdog operations')
        self.cg2.point('op',{x:x for x in ('good_feed','bad_feed','partial_feed','lock','unlock','partial_unlock','load_disabled','load_enabled','halt','resume','clear','pulse')})
        self.cg2.point('presc',{'zero':0,'one':1,'max':255})
    def connect_model(self):
        self.ral.wprot=lambda: bool(self.model.locked)
        for n in ('LOAD','CTRL','FEED','IS','LOCK'): self.ral.write_hooks[n]=self.model.write
        for n,key,m in [('VALUE','value',M),('IS','status',3),('LOCK','locked',1)]:
            self.ral.read_hooks[n]=lambda r,it,key=key,m=m:(getattr(self.model,key),m)
    def drive_defaults(self): self.dut.dbg_halt_i.value=0
    async def post_reset(self):
        cocotb.start_soon(self.checker())
        cocotb.start_soon(self.apb_timing())
    async def apb_timing(self):
        names=('psel','penable','pwrite','paddr','pwdata','pstrb','pprot')
        while True:
            await FallingEdge(self.clk); await ReadOnly()
            before=tuple(int(getattr(self.dut,n).value) for n in names)
            await RisingEdge(self.clk); await ReadOnly()
            after=tuple(int(getattr(self.dut,n).value) for n in names)
            if before!=after: self.sb._err(f'APB controls changed before sampling edge: {before} -> {after}')
    async def checker(self):
        while True:
            await RisingEdge(self.clk); await ReadOnly()
            m=self.model; m.edge(int(self.dut.dbg_halt_i.value))
            irq=int(bool((m.status&1) and (m.ctrl&2)))
            rst=int(bool(m.reset_count))
            if int(self.dut.irq_o.value)!=irq: self.sb._err(f'irq expected {irq}')
            if int(self.dut.wdt_rst_o.value)!=rst: self.sb._err(f'reset expected {rst} count {m.reset_count}')
            if int(self.dut.pready.value)!=1: self.sb._err('APB PREADY must be high')
            addr=int(self.dut.paddr.value)
            err=int(bool(int(self.dut.psel.value) and int(self.dut.penable.value) and (addr & ~3) not in self.ral.by_off))
            if int(self.dut.pslverr.value)!=err: self.sb._err(f'APB PSLVERR expected {err} at {addr:#x}')
    async def setup(self,load=10,ctrl=3):
        await self.ral.write('CTRL',0); await self.ral.write('LOAD',load)
        await self.ral.write('IS',3); await self.ral.write('CTRL',ctrl)
        self.cg2.sample(presc=(ctrl>>8)&255)
    async def reads(self):
        for n in ('LOAD','VALUE','CTRL','FEED','IS','LOCK','IPID'): await self.ral.read(n)

@pyuvm.test()
class wdt_regs(WdtBase):
    async def body(self):
        await self.reg_reset_check(); await self.unmapped_check(8)
        await self.ral.write('LOAD',100); await self.ral.write('CTRL',0x1200); await self.reads()
@pyuvm.test()
class wdt_timeout_irq(WdtBase):
    async def body(self):
        await self.setup(3,1); await self.cycles(12)
        await self.setup(3,3); await self.cycles(15); await self.reads()
        await self.ral.write('IS',1); self.cg2.sample(op='clear'); await self.reads()
@pyuvm.test()
class wdt_reset_pulse(WdtBase):
    async def body(self):
        await self.setup(40,7); await self.cycles(100); self.cg2.sample(op='pulse'); await self.reads()
@pyuvm.test()
class wdt_feed(WdtBase):
    async def body(self):
        await self.setup(30,0x103); await self.cycles(15)
        await self.ral.write('FEED',FEED); self.cg2.sample(op='good_feed'); await self.reads()
@pyuvm.test()
class wdt_badfeed(WdtBase):
    async def body(self):
        await self.setup(100,2); await self.ral.write('FEED',0); self.cg2.sample(op='bad_feed')
        await self.ral.write('FEED',FEED,7); self.cg2.sample(op='partial_feed')
        await self.ral.write('FEED',0xffffffff); await self.reads()
@pyuvm.test()
class wdt_lock(WdtBase):
    async def body(self):
        await self.ral.write('LOAD',100); await self.ral.write('LOCK',0); self.cg2.sample(op='lock')
        await self.ral.write('LOCK',0xffffffff)
        await self.ral.write('LOAD',10); await self.ral.write('CTRL',7); await self.reads()
        await self.ral.write('LOCK',UNLOCK,7); self.cg2.sample(op='partial_unlock'); await self.ral.read('LOCK')
        await self.ral.write('LOCK',UNLOCK); self.cg2.sample(op='unlock'); await self.ral.read('LOCK')
        await self.ral.write('LOAD',20); await self.reads()
@pyuvm.test()
class wdt_load_semantics(WdtBase):
    async def body(self):
        await self.ral.write('LOAD',80); self.cg2.sample(op='load_disabled'); await self.reads()
        await self.ral.write('CTRL',0xff01); self.cg2.sample(presc=255)
        await self.ral.write('LOAD',10); self.cg2.sample(op='load_enabled'); await self.reads()
        await self.cycles(260); await self.reads()
        await self.ral.write('CTRL',0); await self.ral.read('CTRL')
@pyuvm.test()
class wdt_dbg_halt(WdtBase):
    async def body(self):
        await self.setup(50); self.dut.dbg_halt_i.value=1; self.cg2.sample(op='halt')
        await self.cycles(30); await self.reads(); self.dut.dbg_halt_i.value=0
        self.cg2.sample(op='resume'); await self.cycles(10); await self.reads()
@pyuvm.test()
class wdt_rand(WdtBase):
    async def body(self):
        await self.setup(20,7)
        for _ in range(50*self.cfg['scale']):
            op=self.rng.randrange(6)
            if op==0: await self.ral.write('LOAD',self.rng.randrange(1,100))
            elif op==1: await self.ral.write('CTRL',self.rng.randrange(8)|(self.rng.randrange(4)<<8))
            elif op==2: await self.ral.write('FEED',self.rng.choice([FEED,0]))
            elif op==3: await self.ral.write('IS',self.rng.randrange(4))
            elif op==4: await self.ral.read('VALUE')
            else: await self.cycles(self.rng.randrange(1,10))
        await self.reads()

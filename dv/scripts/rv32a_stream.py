# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
"""Pyflow streams installed only in the Task 9 custom target's generator."""
import random

from pygen_src.isa.riscv_instr import riscv_instr
from pygen_src.riscv_directed_instr_lib import riscv_directed_instr_stream
from pygen_src.riscv_instr_gen_config import cfg
from pygen_src.riscv_instr_pkg import riscv_instr_name_t as Name, riscv_reg_t as Reg
from pygen_src.riscv_pseudo_instr import riscv_pseudo_instr
from pygen_src.riscv_instr_pkg import riscv_pseudo_instr_name_t


class Assembly(riscv_instr):
    def __init__(self, asm):
        super().__init__()
        self.asm = asm

    def convert2asm(self, prefix=""):
        return self.asm + (f" #{self.comment}" if self.comment else "")


class M1AAtomicStream(riscv_directed_instr_stream):
    def atomic_instr(self, name, rd, base, source):
        instr = riscv_instr.get_rand_instr(include_instr=[name])
        instr.rd, instr.rs1, instr.rs2 = rd, base, source
        instr.aq, instr.rl = random.randrange(2), random.randrange(2)
        return instr

    def randomize(self):
        regs = [reg for reg in Reg if reg != Reg.ZERO and reg not in cfg.reserved_regs]
        base, rd, src, save = random.sample(regs, 4)
        page = cfg.amo_region[0]
        offset = random.randrange(0, page.size_in_bytes, 4)
        addr = riscv_pseudo_instr()
        addr.pseudo_instr_name = riscv_pseudo_instr_name_t.LA
        addr.rd, addr.imm_str = base, f"{page.name}+{offset}"
        self.instr_list = [addr]
        if self.name.startswith("m1a_lr_sc"):
            # An asynchronous trap would invalidate the reservation only on the
            # IRQ DUT path. Keep this window transparent to the shared oracle.
            if self.name.startswith("m1a_lr_sc_irq"):
                self.instr_list.append(Assembly(f"csrrci {save.name.lower()}, mstatus, 8"))
            self.instr_list.append(self.atomic_instr(Name.LR_W, rd, base, Reg.ZERO))
            for _ in range(random.randrange(8)):
                self.instr_list.append(Assembly(f"addi {src.name.lower()}, {src.name.lower()}, {random.randrange(-16, 16)}"))
            self.instr_list.append(self.atomic_instr(Name.SC_W, rd, base, src))
            if random.randrange(2):
                # Explicitly exercise SC failure after the successful SC.
                self.instr_list.append(self.atomic_instr(Name.SC_W, rd, base, src))
            if self.name.startswith("m1a_lr_sc_irq"):
                self.instr_list.append(Assembly(f"csrs mstatus, {save.name.lower()}"))
        else:
            for _ in range(random.randint(1, 6)):
                name = random.choice(riscv_instr.instr_category["AMO"])
                self.instr_list.append(self.atomic_instr(name, rd, base, random.choice([src, rd])))
            self.instr_list.append(Assembly(f"lw {rd.name.lower()}, 0({base.name.lower()})"))
        self.post_randomize()

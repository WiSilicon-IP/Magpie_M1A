# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Transaction-level model of the implemented single-hart Debug Module subset.

The model assumes the debugger waits for each command to finish; cycle-level
busy and asynchronous hart transitions must be checked separately.
"""
DATA0, DATA1, CONTROL, STATUS, HARTINFO, ABSTRACTCS, COMMAND, NEXTDM = (4, 5, 16, 17, 18, 22, 23, 29)


class DmReference:
    def __init__(self):
        self.active = False
        self.data = [0, 0]
        self.haltreq = self.ndmreset = False
        self.cmderr = 0
        self.havereset = self.resumeack = self.resume_pending = False

    def tick(self, hart, havereset):
        self.havereset |= bool(havereset)
        if self.resume_pending and not hart.halted:
            self.resumeack, self.resume_pending = True, False

    def write(self, addr, value, hart):
        if addr == CONTROL:
            self.active = bool(value & 1)
            if not self.active:
                self.data = [0, 0]
                self.haltreq = self.ndmreset = False
                self.cmderr = 0
                self.havereset = self.resumeack = self.resume_pending = False
            else:
                self.haltreq = bool(value & (1 << 31))
                self.ndmreset = bool(value & 2)
                if value & (1 << 28):
                    self.havereset = False
                if value & (1 << 30) and not self.haltreq:
                    self.resumeack, self.resume_pending = False, True
                    self.tick(hart, False)
        elif self.active and addr in (DATA0, DATA1):
            self.data[addr - DATA0] = value & 0xffffffff
        elif self.active and addr == ABSTRACTCS:
            self.cmderr &= ~((value >> 8) & 7)
        elif self.active and addr == COMMAND and not self.cmderr:
            cmdtype, size = (value >> 24) & 255, (value >> 20) & 7
            transfer, write = (value >> 17) & 1, (value >> 16) & 1
            regno = value & 0xffff
            if cmdtype or size != 2 or value & (1 << 18):
                self.cmderr = 2
            elif transfer and not hart.halted:
                self.cmderr = 4
            elif transfer and (hart.error or regno not in hart.regs):
                self.cmderr = 2
            elif transfer and not write:
                self.data[0] = hart.regs[regno]

    def expected(self, addr, hart):
        # Only fields whose values are determined by transaction history.
        if addr in (DATA0, DATA1):
            return self.data[addr - DATA0], 0xffffffff
        if addr == CONTROL:
            return (int(self.active) | (int(self.ndmreset) << 1) |
                    (int(self.haltreq) << 31)), 0xffffffff
        if addr == STATUS:
            status = 0x82 | (3 << (8 if hart.halted else 10))
            status |= int(self.resumeack) * (3 << 16)
            status |= int(self.havereset) * (3 << 18)
            return status, 0xffffffff
        if addr == HARTINFO:
            return 0x001027b0, 0xffffffff
        if addr == ABSTRACTCS:
            return 2 | (self.cmderr << 8), 0xffffffff
        if addr == NEXTDM:
            return 0, 0xffffffff
        return None

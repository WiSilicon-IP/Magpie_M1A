# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""RISC-V debug 0.13.2 system-bus register fields and expectations."""
SBCS, SBADDRESS0, SBDATA0 = 0x38, 0x39, 0x3c
BUSYERROR, BUSY = 1 << 22, 1 << 21
READONADDR, AUTOINCREMENT, READONDATA = 1 << 20, 1 << 16, 1 << 15
ERROR = 7 << 12

class SbaReference:
    def __init__(self, sbcs):
        self.version = (sbcs >> 29) & 7
        self.sbasize = (sbcs >> 5) & 127
        self.supported = {n for n in range(3) if sbcs & (1 << n)}
        self.address = 0
        self.data = 0
        self.error = 0
        self.busyerror = False
        self.reset()

    @staticmethod
    def config(size=2, autoincrement=False, readonaddr=False, readondata=False):
        return ((size << 17) | (AUTOINCREMENT if autoincrement else 0) |
                (READONADDR if readonaddr else 0) | (READONDATA if readondata else 0))

    def advance(self, size):
        self.address = (self.address + (1 << size)) & 0xffffffff

    def reset(self):
        self.address = self.data = self.error = 0
        self.busy = self.busyerror = False
        self.control = 2 << 17
        self.pending = None

    def sbcs(self):
        capabilities = sum(1 << n for n in self.supported)
        return ((self.version << 29) | (int(self.busyerror) << 22) |
                (int(self.busy) << 21) | self.control | (self.error << 12) |
                (self.sbasize << 5) | capabilities)

    def write_control(self, value):
        if self.busy:
            raise ValueError('sbcs writes while busy are undefined')
        self.busyerror &= not bool(value & BUSYERROR)
        self.error &= ~((value >> 12) & 7)
        self.control = value & (READONADDR | (7 << 17) | AUTOINCREMENT | READONDATA)

    def access(self, register, write, value=0):
        """Apply a DMI register access; return value and pending bus request.

        Complete pending requests separately with complete(). Calling code
        determines bus/alignment errors according to the implementation.
        """
        if register == SBCS:
            if write: self.write_control(value)
            return self.sbcs(), None
        if self.busy:
            if register == SBDATA0 or (register == SBADDRESS0 and write):
                self.busyerror = True
            return (self.address if register == SBADDRESS0 else self.data), None
        if register == SBADDRESS0:
            if write: self.address = value & 0xffffffff
            trigger = write and not (self.error or self.busyerror) and bool(self.control & READONADDR)
            result = self.address
        elif register == SBDATA0:
            result = self.data
            if self.error or self.busyerror:
                return result, None
            if write: self.data = value & 0xffffffff
            trigger = write or bool(self.control & READONDATA)
        else:
            raise ValueError('unknown SBA register')
        if trigger:
            size = (self.control >> 17) & 7
            if size not in self.supported:
                self.error = 4
            elif self.address & ((1 << size) - 1):
                self.error = 3
            else:
                self.busy = True
                self.pending = {'write': bool(write and register == SBDATA0),
                                'address': self.address, 'size': size, 'data': self.data}
        return result, self.pending

    def complete(self, data=0, error=0):
        if not self.busy or self.pending is None:
            raise ValueError('no pending SBA request')
        if error:
            self.error = error
        else:
            if not self.pending['write']:
                self.data = data & 0xffffffff
            if self.control & AUTOINCREMENT:
                self.advance(self.pending['size'])
        self.pending, self.busy = None, False

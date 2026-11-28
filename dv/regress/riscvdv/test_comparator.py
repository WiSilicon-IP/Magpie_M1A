#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import unittest
from runner import compare_with_mtval_rule

class MtvalRuleTest(unittest.TestCase):
    def setUp(self):
        self.d = {'idx': 5, 'pc': 0x200, 'instr': 0x34302573, 'rd': 10, 'wdata': 0}
        self.s = {**self.d, 'wdata': 0x2000}
        self.t = {'idx': 5, 'event': 'enter', 'pc': 0x100, 'mcause': 2}
        self.e = {'pc': 0x100, 'cause': 2, 'instr': 0x2000}

    def check(self, expected, d=None, s=None, traps=None, exceptions=None):
        actual = compare_with_mtval_rule([d or self.d], [s or self.s], traps if traps is not None else [self.t], exceptions if exceptions is not None else [self.e])
        self.assertEqual((actual[0], actual[3]), (expected, int(expected)))

    def test_allowed(self): self.check(True)
    def test_other_cause(self): self.check(False, traps=[{**self.t, 'mcause': 3}])
    def test_other_encoding(self): self.check(False, s={**self.s, 'wdata': 0x2001})
    def test_32_bit(self): self.check(False, exceptions=[{**self.e, 'instr': 0x2003}], s={**self.s, 'wdata': 0x2003})
    def test_other_csr(self): self.check(False, d={**self.d, 'instr': 0x34202573}, s={**self.s, 'instr': 0x34202573})
    def test_wrong_trap(self): self.check(False, exceptions=[{**self.e, 'pc': 0x102}])
    def test_later_trap_overrides(self):
        self.check(False, traps=[self.t, {**self.t, 'idx': 5, 'pc': 0x104, 'mcause': 3}], exceptions=[self.e, {'pc': 0x104, 'cause': 3, 'instr': 0x2000}])
    def test_future_trap(self): self.check(False, traps=[{**self.t, 'idx': 6}])
    def test_other_structural_difference(self): self.check(False, s={**self.s, 'pc': 0x204})
    def test_nonzero_dut(self): self.check(False, d={**self.d, 'wdata': 1})

if __name__ == '__main__': unittest.main()

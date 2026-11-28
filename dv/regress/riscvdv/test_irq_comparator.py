#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import unittest
import tempfile
from pathlib import Path
from irq_comparator import InterruptTraceError, strip_interrupts, compare_interrupt_transparent, validate_resumed_traps
from inject_irq import inject_irq


class InterruptInjectionTest(unittest.TestCase):
    def test_trap_csr_probe_is_replaced_without_moving_following_code(self):
        sweep = ''.join(f'                  csrr x6, 0x{x:03x}\n' for x in (0x341, 0x342, 0x343, 0x344, 0xc00))
        source = 'init_machine_mode:\nli x12, 0x1a00\ncsrw 0x300, x12\nli x12, 0x0\ncsrw 0x304, x12\nmret\ninit:\n' + sweep + 'mtvec_handler:\n j j18_resume_trap_handler\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'firmware.S'
            path.write_text(source)
            inject_irq(path)
            result = path.read_text()
            self.assertIn('li x12, 0x1a80\ncsrw 0x300, x12', result)
            self.assertIn('li x12, 0x888\ncsrw 0x304, x12', result)
            self.assertEqual(result.count('.4byte 0x00000313'), 4)
            self.assertIn('                  csrr x6, 0xc00\n', result)
            self.assertNotIn('                  csrr x6, 0x341\n', result)
            path.write_text(source.replace('csrr x6, 0xc00', 'csrr x5, 0xc00'))
            with self.assertRaises(ValueError):
                inject_irq(path)

class InterruptComparatorTest(unittest.TestCase):
    def setUp(self):
        self.commits = [{'idx': 0, 'pc': 0x100, 'instr': 0x13},
                        {'idx': 1, 'pc': 0x500, 'instr': 0x13},
                        {'idx': 2, 'pc': 0x504, 'instr': 0x30200073},
                        {'idx': 3, 'pc': 0x104, 'instr': 0x13}]
        self.events = [{'idx': 1, 'event': 'enter', 'mcause': 0x80000003,
                        'mepc': 0x104, 'mie': 8, 'mip': 8, 'mstatus': 8},
                       {'idx': 2, 'event': 'mret', 'mcause': 0, 'mepc': 0x104}]
    def test_valid(self):
        commits, sync, counts = strip_interrupts(self.commits, self.events)
        self.assertEqual([c['pc'] for c in commits], [0x100, 0x104])
        self.assertEqual(counts, {3: 1})
        self.assertEqual(sync, [])
    def test_forced_wrong_mepc(self):
        self.events[0]['mepc'] += 2
        with self.assertRaises(InterruptTraceError): strip_interrupts(self.commits, self.events)
    def test_entry_after_same_edge_retirement(self):
        self.commits.insert(1, {'idx': 1, 'pc': 0x102, 'instr': 0x13})
        for i, commit in enumerate(self.commits):
            commit['idx'] = i
        self.events[0]['idx'] = 2
        self.events[1]['idx'] = 3
        program, _, _ = strip_interrupts(self.commits, self.events)
        self.assertEqual([c['pc'] for c in program], [0x100, 0x102, 0x104])
    def test_skipped_resume(self):
        self.commits[3]['pc'] += 2
        with self.assertRaises(InterruptTraceError): strip_interrupts(self.commits, self.events)
    def test_exit_store_must_not_truncate_resume(self):
        # An interrupt just before write_tohost must include the first exit
        # stub retirement; observing its store in MEM is not enough.
        with self.assertRaises(InterruptTraceError):
            strip_interrupts(self.commits[:3], self.events)
        program, _, counts = strip_interrupts(self.commits, self.events)
        self.assertEqual([c['pc'] for c in program], [0x100, 0x104])
        self.assertEqual(counts, {3: 1})
        self.commits[3]['pc'] = 0x108
        with self.assertRaises(InterruptTraceError):
            strip_interrupts(self.commits, self.events)
    def test_resumed_instruction_can_trap_before_retiring(self):
        self.commits[3]['pc'] = 0x500
        self.events.append({'idx': 3, 'event': 'enter', 'pc': 0x104,
                            'mepc': 0x104, 'mcause': 2, 'instr': 0xabcdef03})
        program, sync, _ = strip_interrupts(self.commits, self.events)
        self.assertEqual([c['pc'] for c in program], [0x100, 0x500])
        self.assertEqual(sync, [self.events[-1]])
        exception = {'pc': 0x104, 'cause': 2, 'instr': 0xabcdef03}
        validate_resumed_traps(self.events, [exception])
        with self.assertRaises(InterruptTraceError):
            validate_resumed_traps(self.events, [dict(exception, cause=3)])
        compressed = dict(exception, instr=0xa000)
        self.events[-1]['instr'] = 0
        validate_resumed_traps(self.events, [compressed], b'\x00\xa0', 0x104)
        with self.assertRaises(InterruptTraceError):
            validate_resumed_traps(self.events, [compressed], b'\x01\xa0', 0x104)
        with self.assertRaises(InterruptTraceError):
            validate_resumed_traps(self.events, [compressed])
        self.events[-1]['pc'] = 0x106
        with self.assertRaises(InterruptTraceError): strip_interrupts(self.commits, self.events)
    def test_skipped_program_commit_fails_comparison(self):
        spike = [dict(self.commits[0], rd=0, wdata=0),
                 dict(self.commits[3], rd=0, wdata=0),
                 dict(self.commits[3], idx=4, pc=0x108, rd=0, wdata=0)]
        dut = [dict(row, rd=0, wdata=0) for row in self.commits]
        ok, _, _, _, _ = compare_interrupt_transparent(dut, spike, self.events, [])
        self.assertFalse(ok)
    def test_duplicated_program_commit_fails_comparison(self):
        spike = [dict(self.commits[0], rd=0, wdata=0),
                 dict(self.commits[3], rd=0, wdata=0)]
        dut = [dict(row, rd=0, wdata=0) for row in self.commits]
        dut.append(dict(dut[-1], idx=4))
        ok, _, _, _, _ = compare_interrupt_transparent(dut, spike, self.events, [])
        self.assertFalse(ok)
    def test_not_pending(self):
        self.events[0]['mip'] = 0
        with self.assertRaises(InterruptTraceError): strip_interrupts(self.commits, self.events)
    def test_not_enabled(self):
        self.events[0]['mie'] = 0
        with self.assertRaises(InterruptTraceError): strip_interrupts(self.commits, self.events)
    def test_missing_return(self):
        with self.assertRaises(InterruptTraceError): strip_interrupts(self.commits, self.events[:1])

if __name__ == '__main__': unittest.main()

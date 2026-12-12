# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import runner


class TextStoreCheckTest(unittest.TestCase):
    def check(self, record):
        with tempfile.TemporaryDirectory(dir=runner.WORK) as tmp:
            work = Path(tmp)
            (work / 'spike.log').write_text(record + '\n')
            sections = type('Result', (), {'stdout': '  0 .text 00000100 00001000 00001000 00000000 2**2\n'})()
            with patch.object(runner.subprocess, 'run', return_value=sections):
                runner.check_text_stores(work)
            return (work / 'text_store_check.json').read_text()

    def test_store_outside_text_and_load_in_text(self):
        self.check('core 0: 3 0x00001000 (0x00242023) mem 0x00001100 0x00000001\n'
                   'core 0: 3 0x00001004 (0x00042083) x1 0x00000001 mem 0x00001000')

    def test_store_overlapping_text_boundary(self):
        with self.assertRaisesRegex(RuntimeError, 'store overlaps'):
            self.check('core 0: 3 0x00001200 (0x00242023) mem 0x00000ffe 0x00000001')

    def test_compressed_store_inside_text(self):
        with self.assertRaisesRegex(RuntimeError, 'store overlaps'):
            self.check('core 0: 3 0x00001200 (0xc004) mem 0x00001080 0x00000001')


if __name__ == '__main__':
    unittest.main()

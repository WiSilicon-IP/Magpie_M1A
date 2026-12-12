# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""magpie_dv -- reusable Python (cocotb + pyuvm) verification library for the
Magpie M1A APB peripherals.

Layers (see dv/common/pydv/docs/pydv_user_guide.html):
    clkrst      clock / reset helpers
    apb         APB4 agent: item, driver, monitor, sequencer, sequences
    ral         register model built from the regtool spec (regs/*.yaml|json)
    scoreboard  named in-order expected/actual streams
    cov         lightweight covergroups (JSON export, merge, HTML)
    env         base env/test: APB agent + RAL predictor + scoreboard + coverage
"""
from .clkrst import start_clock, reset_dut, ClkRst          # noqa: F401
from .apb import ApbItem, ApbAgent, ApbBus, ApbXferSeq       # noqa: F401
from .ral import RegModel, RegAccessError                   # noqa: F401
from .scoreboard import Scoreboard                          # noqa: F401
from .cov import Covergroup, CoverageDB                     # noqa: F401
from .env import MagpieEnv, MagpieTest, ip_config           # noqa: F401

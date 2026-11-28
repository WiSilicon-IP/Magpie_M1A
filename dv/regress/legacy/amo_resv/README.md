<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# amo_resv

New RV32A=1 directed reservation test derived from the rv32a_directed harness.
Firmware performs LR, an ordinary store to the reserved word, then SC.
It requires a nonzero SC result and checks that the store value remains.
This is self-checking because reservation success is architecturally nondeterministic.
The simulation and firmware outputs are confined to WORK.

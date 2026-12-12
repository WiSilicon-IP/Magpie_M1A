<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Memory wrapper

Port of phase_02_01_mem_wrapper and gate_02_01.
Rebuilds original firmware and tb_equiv in WORK.
Compares wrapper and bare core commits for ten wait configurations.
Requires the same accepted write count in every configuration.
Checks the legacy structural freeze and wrapper assertions.
VCS elaboration replaces Verilator lint.

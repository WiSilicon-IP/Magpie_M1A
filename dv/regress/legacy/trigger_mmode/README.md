<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# trigger_mmode

New machine-mode directed trigger CSR firmware using the PMP core harness.
Checks selection, invalid selection, tinfo, tdata2 and tdata1 WARL filtering.
Action-zero store and execute probes check the observed RTL behavior; they do not
claim the requested breakpoint functionality, which is RTL-SUSPECT.
CSR writes are spaced before readback due to a separate forwarding RTL-SUSPECT.
Spike lockstep is not used because trigger models differ. See the job report.

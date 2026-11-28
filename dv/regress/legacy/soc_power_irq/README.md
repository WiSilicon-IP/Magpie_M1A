<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# power_irq SoC gate

Runs the firmware lane's SoC VCS testbench with POWER_MTIME_LOOP enabled.
The firmware's BSP checks and SoC PASS mailbox are required. The example does
not report interrupt latency; the sweep separately measures trap-entry latency.
Older checkouts without the example use the snapshot in power_irq.c, copied
from develop; builds are staged entirely under WORK. VCS_EXTRA and SIM_EXTRA
are passed through. The SoC bench has a one-million-cycle watchdog.

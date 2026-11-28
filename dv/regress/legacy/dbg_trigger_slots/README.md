<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Debug trigger slot coverage

Adapted from the legacy `debug_trigger` DMI test. It tests execution slots 0
and 1, data slots 2 and 3, cross-boundary and aligned fetches, word-sized
load watchpoints and a store watchpoint. Checks precise DPC, suppressed side
effects and one-shot suppression on resume. PASS requires all checks.

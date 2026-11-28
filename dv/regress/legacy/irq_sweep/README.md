<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Interrupt instruction sweep

The no-interrupt reference is checked against Spike; each injected interrupt
is checked against that reference for commits, writes, cause and mepc. Trap
entry latency is measured from the TB assertion edge. The conservative test
threshold is 64 + 4*ILAT + 2*max(DLAT,SLOW_LAT) cycles: 64 allows a 35-cycle
iterative divide (rtl/div.v) plus 29 cycles of drain/redirect margin, four instruction fetch
stalls and two data stalls are added. This is a test threshold, not a formal
proof for arbitrary instruction streams or multiple consecutive operations.
The opt-in classes slow_b2b, slow_use, slow_branch loop on the data window;
example: SWEEP_ARGS="--classes slow_b2b,slow_use,slow_branch --lat 0:0 --slow-lat 8".
Use --step N to sample injection cycles instead of testing every cycle.
The window applies only to the first eight data words. Other addresses use DLAT.
Results include every measured latency and the maximum per class. All three
level interrupt sources are injected at each cycle around the block.

<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# tgl_imm

New deterministic immediate stimulus using the legacy commit-trace harness.
It walks U immediates, all CSR zimm values, branch and compressed offsets and registers.
Taken compressed jumps and JALs exercise positive offsets and backward jumps.
The RV32IMAC firmware is built both at zero and at Spike's 0x80000000 base.
Pass requires the complete retired trace to match Spike's PC, instruction and writeback.
Large positive JAL offsets above bit 11 are not yet exercised by this test.

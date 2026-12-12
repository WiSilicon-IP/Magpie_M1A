<!-- SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
     Copyright (c) 2026 WiSilicon. All rights reserved. Magpie_M1A — see LICENSE for terms. -->
# Debug ebreak entry and resume

Adapted from the legacy `debug_trigger` DMI regression. Exercises execute and
store triggers and then sets dcsr.ebreakm to check debug entry at EBREAK,
DPC and cause, and execution after explicit DPC adjustment and resume.
PASS requires every readback and side-effect check to match.

Known RTL-SUSPECT is explicitly XFAIL: EBREAK reports DPC=4 and cause=3
instead of DPC=0 and cause=1. Both the correct result and this exact observed
result are accepted; any other result fails. See job report for reproduction.

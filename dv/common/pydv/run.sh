#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
# wrapper: activate venv + env, run dv/common/pydv/run.py
R=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
source "$R/flow/lib/env.sh" >/dev/null 2>&1 || true
VENV=${PYDV_VENV:-$HOME/tools/venv/pydv}
. "$VENV/bin/activate"
exec python "$R/dv/common/pydv/run.py" "$@"

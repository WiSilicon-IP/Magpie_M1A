#!/bin/bash
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
set -e
source "$(dirname "$(realpath "$0")")/../../../flow/lib/env.sh"
exec "$@"

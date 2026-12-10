#!/usr/bin/env bash
# Onboard the regional partner workspaces. Each one gets its own FAQ pages, which
# cover the same questions partners everywhere ask.
set -euo pipefail
"$LAB_PYTHON" "$LAB_ROOT/scenarios/inc-04/onboard_partners.py" "$APP_URL"

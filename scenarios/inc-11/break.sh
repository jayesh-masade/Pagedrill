#!/usr/bin/env bash
# People ask about a few policies; then the updated policy documents are published.
set -euo pipefail
"$LAB_PYTHON" "$LAB_ROOT/scenarios/inc-11/policy_update.py" "$APP_URL"

#!/usr/bin/env bash
# Engineers use the internal SRE knowledge base, as they do every day.
set -euo pipefail
"$LAB_PYTHON" "$LAB_ROOT/scenarios/inc-14/internal_questions.py" "$APP_URL"

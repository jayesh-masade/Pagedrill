#!/usr/bin/env bash
# The nightly knowledge-base refresh: re-ingest the whole corpus through the service.
set -euo pipefail
"$LAB_PYTHON" "$LAB_ROOT/scripts/ingest_corpus.py" --app-url "$APP_URL"

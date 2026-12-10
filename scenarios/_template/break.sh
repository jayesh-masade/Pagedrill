#!/usr/bin/env bash
# Optional. The environment trigger for the incident: a data refresh, seeded rows,
# a toxiproxy toxic, a mock model fault.
#
# It runs after the broken service starts at `lab start`, and again on a clean
# environment before every `lab ship`, so grading always replays the trigger.
# That makes "fixing" the environment by hand pointless, and it means this
# script must be safe to run repeatedly.
#
# Available: $LAB_ROOT, $LAB_PYTHON, $APP_URL, $MOCKLLM_URL, $TOXIPROXY_URL
set -euo pipefail

# Examples:
# "$LAB_PYTHON" "$LAB_ROOT/scripts/ingest_corpus.py" --app-url "$APP_URL"
# curl -fsS -X POST "$MOCKLLM_URL/admin/faults" -H 'content-type: application/json' \
#   -d '{"scope": "chat", "rate_limit": {"limit": 5, "window_s": 2}}'
# curl -fsS -X POST "$TOXIPROXY_URL/proxies/redis/toxics" \
#   -d '{"type": "latency", "attributes": {"latency": 800}}'

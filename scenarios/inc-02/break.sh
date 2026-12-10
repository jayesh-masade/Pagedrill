#!/usr/bin/env bash
# The model provider starts enforcing a per-second quota on chat completions.
# Every request counts against it, including the ones it rejects.
set -euo pipefail
curl -fsS -X POST "$MOCKLLM_URL/admin/faults" -H 'content-type: application/json' \
  -d '{"scope": "chat", "rate_limit": {"limit": 8, "window_s": 1, "count_rejected": true}}' > /dev/null

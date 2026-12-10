#!/usr/bin/env bash
# A model gateway brown-out: the next 30 chat completions are accepted and never answered.
set -euo pipefail
curl -fsS -X POST "$MOCKLLM_URL/admin/faults" -H 'content-type: application/json' \
  -d '{"scope": "chat", "hang_next": 30}' > /dev/null

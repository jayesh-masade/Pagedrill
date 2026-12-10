#!/usr/bin/env bash
# A short model gateway outage: the next 60 chat completions are rejected, then it recovers.
set -euo pipefail
curl -fsS -X POST "$MOCKLLM_URL/admin/faults" -H 'content-type: application/json' \
  -d '{"scope": "chat", "fail_next": 60, "retry_after_s": 0}' > /dev/null

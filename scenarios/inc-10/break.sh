#!/usr/bin/env bash
# The model generates at a realistic pace: about 12 tokens per second.
set -euo pipefail
curl -fsS -X POST "$MOCKLLM_URL/admin/faults" -H 'content-type: application/json' \
  -d '{"stream_chunk_delay_ms": 80}' > /dev/null

#!/usr/bin/env bash
# The model provider is slow today: every chat completion takes about 0.4 s longer.
set -euo pipefail
curl -fsS -X POST "$MOCKLLM_URL/admin/faults" -H 'content-type: application/json' \
  -d '{"scope": "chat", "latency_ms": 400}' > /dev/null
# Answers cached before the release are gone (the answer cache was emptied during the rollout).
cd "$LAB_ROOT"
docker compose exec -T redis sh -c "redis-cli --scan --pattern 'answer:*' | xargs -r redis-cli DEL" > /dev/null

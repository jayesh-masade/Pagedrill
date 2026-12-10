#!/usr/bin/env bash
# Redis gets slow: every reply takes about 1.5 seconds longer.
set -euo pipefail
curl -s -o /dev/null -X DELETE "$TOXIPROXY_URL/proxies/redis/toxics/slow_cache" || true
curl -fsS -X POST "$TOXIPROXY_URL/proxies/redis/toxics" -H 'content-type: application/json' \
  -d '{"name": "slow_cache", "type": "latency", "stream": "downstream", "attributes": {"latency": 1500, "jitter": 0}}' > /dev/null

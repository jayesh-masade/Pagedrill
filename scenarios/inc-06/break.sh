#!/usr/bin/env bash
# The model gateway gets slower: every call to it takes about 300 ms longer.
set -euo pipefail
curl -s -o /dev/null -X DELETE "$TOXIPROXY_URL/proxies/mockllm/toxics/gateway_latency" || true
curl -fsS -X POST "$TOXIPROXY_URL/proxies/mockllm/toxics" -H 'content-type: application/json' \
  -d '{"name": "gateway_latency", "type": "latency", "stream": "upstream", "attributes": {"latency": 300, "jitter": 0}}' > /dev/null

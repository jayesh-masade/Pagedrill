#!/usr/bin/env bash
# Answers cached before the release are gone (the answer cache was emptied during the rollout).
set -euo pipefail
cd "$LAB_ROOT"
docker compose exec -T redis sh -c "redis-cli --scan --pattern 'answer:*' | xargs -r redis-cli DEL" > /dev/null

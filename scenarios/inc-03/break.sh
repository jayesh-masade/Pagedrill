#!/usr/bin/env bash
# Production-size conversation history: one million archived turns, imported in parallel
# batches so their physical order on disk does not follow the id order.
set -euo pipefail
cd "$LAB_ROOT"
docker compose exec -T postgres psql -U assist -d assist -v ON_ERROR_STOP=1 -q <<'SQL' > /dev/null
INSERT INTO messages (id, session_id, role, content, created_at)
SELECT base.max_id + g,
       'arch-' || lpad((g / 6)::text, 7, '0'),
       CASE WHEN g % 2 = 0 THEN 'user' ELSE 'assistant' END,
       'Archived conversation turn ' || g,
       now() - ((1000000 - g) || ' seconds')::interval
FROM generate_series(1, 1000000) AS g,
     (SELECT COALESCE(max(id), 0) AS max_id FROM messages) AS base
ORDER BY (g::bigint * 7919) % 1000033;
SELECT setval(pg_get_serial_sequence('messages', 'id'), (SELECT max(id) FROM messages));
ANALYZE messages;
SQL

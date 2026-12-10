#!/usr/bin/env bash
# The support desk's five long-running conversations: each has about ninety earlier turns.
set -euo pipefail
cd "$LAB_ROOT"
docker compose exec -T postgres psql -U assist -d assist -v ON_ERROR_STOP=1 -q <<'SQL' > /dev/null
INSERT INTO messages (session_id, role, content)
SELECT 'agent-desk-' || lpad(desk::text, 2, '0'),
       CASE WHEN n % 2 = 1 THEN 'user' ELSE 'assistant' END,
       CASE WHEN n % 2 = 1
            THEN 'Customer follow-up ' || ((n + 1) / 2) || ': they are asking again about sync schedules, backfills and what happens to paused pipelines.'
            ELSE 'Answer ' || (n / 2) || ': syncs follow the configured interval or cron schedule, backfills reload a date range without a full re-sync, and paused pipelines keep their state for 45 days before the next run starts with a full historical sync.'
       END
FROM generate_series(1, 5) AS desk, generate_series(1, 180) AS n
ORDER BY desk, n;
SQL

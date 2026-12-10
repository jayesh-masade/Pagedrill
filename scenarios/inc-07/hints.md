## Hint 1
`/health` says postgres failed, yet Postgres is up and idle. Ask Postgres what the service's
connections are doing: `docker compose exec postgres psql -U assist -d assist -c "SELECT state,
count(*) FROM pg_stat_activity WHERE datname = 'assist' GROUP BY 1"`. Then restart the service
(`docker compose restart app`) and confirm that it works again.

## Hint 2
After a restart the service is fine until the gateway fails some requests. You can cause that
yourself: `curl -X POST localhost:8001/admin/faults -H 'content-type: application/json' -d
'{"scope": "chat", "fail_next": 60, "retry_after_s": 0}'`, then `lab load 5`. Something is used
up by each failed request and never given back. The connection pool has 10 connections.

## Hint 3
`answer_question` in `assist/rag.py` takes a connection with `pool.acquire()` and returns it
with `pool.release()` at the end. When the model call in between raises, the release never
runs. Use `async with pool.acquire()`, or better, do not hold a database connection while
waiting for the model at all: go back to short pool calls before and after.

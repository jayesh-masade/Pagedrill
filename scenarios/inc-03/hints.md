## Hint 1
Only requests with a `session_id` fail. Find the exception in the service log, then look at the
Postgres log: `docker compose logs postgres | tail -40`. Which statement is being cancelled?

## Hint 2
A lookup by `session_id` should take well under a millisecond. Ask Postgres how it runs it:
`docker compose exec postgres psql -U assist -d assist -c "EXPLAIN SELECT role, content FROM messages WHERE session_id = 'x' ORDER BY id DESC LIMIT 8"`
and compare `\d messages` with what `migrations/002_conversation_history.sql` created.

## Hint 3
Migration 003 rebuilt `messages` as a new table and renamed it. The index on
`(session_id, id DESC)` from migration 002 belonged to the old table and was dropped with it.
Add a new migration that recreates the index. Raising `db_statement_timeout_ms` only swaps the
errors for slow requests.

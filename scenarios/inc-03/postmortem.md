# Postmortem: conversation follow-ups failed after a table rebuild lost an index

**Impact.** Every `/ask` request with a `session_id` failed with 500 (about a quarter of
traffic). One-off questions were unaffected. Postgres CPU was saturated by full scans.

**Timeline.**
- Release 1.5.0 added `tenant_id` to `messages` by building a new table, copying the rows,
  dropping the old table and renaming the new one (migration 003).
- The index `messages_session_id_idx (session_id, id DESC)` belonged to the old table. It was
  dropped with it and never recreated.
- With a few hundred rows nobody noticed.
- The archive import brought the table to a million rows. The history lookup now walked the whole
  primary key looking for one session, ran past the 250 ms statement timeout and was cancelled.

**Root cause.** A schema change that rebuilt a table without carrying its indexes over.
`CREATE TABLE ... ; INSERT ... SELECT; DROP; RENAME` copies data, not indexes.

**Why the timeout is not the fix.** Raising `db_statement_timeout_ms` turns errors into
requests that take most of a second each and keeps Postgres saturated. The timeout did its job:
it surfaced a query that must never be slow.

**Fix.** Migration 004 recreates the index. The lookup is back to a fraction of a millisecond.

**Guard.** At startup the service checks that the indexes its interactive queries depend on
exist, and refuses to start without them, so the next lost index fails the deploy instead of
production traffic.

**Signals that pointed at it.**
- Service log: `QueryCanceledError: canceling statement due to statement timeout`.
- Postgres log: the cancelled statement, `SELECT role, content FROM messages WHERE session_id = ...`.
- Traces: the `history` span takes 250 ms and ends in an error.
- `EXPLAIN`: `Index Scan Backward using messages_v2_pkey` with a filter instead of an index condition.

**Lessons.**
- After any table rebuild, diff the indexes and constraints before and after.
- Test migrations against production-size data, not an empty table.
- A timeout that fires is information. Find the slow query before touching the limit.

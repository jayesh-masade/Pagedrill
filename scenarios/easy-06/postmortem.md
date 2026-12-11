# Postmortem: the statement timeout was shorter than the fastest search

**Impact.** Every `POST /ask` and `GET /ask/stream` request failed with HTTP 500 from the
moment release 1.5.0 went out. `/extract` does not use the database and kept working.

**Root cause.** Release 1.5.0 lowered `db_statement_timeout_ms` in `assist/config.py` from
250 to 10. A vector search takes 30 to 50 ms here, so Postgres cancelled every one of them.

**Fix.** Set `db_statement_timeout_ms` back to 250.

**Signals that pointed at it.**
- Service log: `QueryCanceledError: canceling statement due to statement timeout`, raised
  in `vector_search`.
- Postgres log: the same message, with the cancelled SQL statement under it.
- Jaeger: the `retrieve` span carries the error; before the release the same span
  succeeded in 30 to 50 ms, so the query itself was never slow.
- `/health` stayed green because its check query is far quicker than the limit.

**Lessons.**
- "Timeout" errors have two possible causes: the work got slower, or the limit got shorter.
  Compare the duration before and after to tell which.
- When an error comes from another system, read that system's log as well.

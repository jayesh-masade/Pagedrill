# Postmortem: a connection leak on the error path took the service down after a gateway blip

**Impact.** After a short model gateway outage, every `/ask` request hung and `/health`
reported Postgres as failed. The service stayed down after the gateway recovered, until
instances were restarted.

**Timeline.**
- Release 1.5.0 changed `answer_question` to hold one database connection for the whole
  request: acquire, read history, call the model, write the turn, release.
- The gateway rejected chat completions for about half a minute.
- Each request that failed at the model call raised before `pool.release(conn)` ran.
- After ten failed requests the pool of ten connections was gone. Every later request waited
  forever in `pool.acquire()`.

**Root cause.** A resource acquired without `try/finally` or a context manager, so the error
path skipped the release. The happy path was correct, which is why it passed review and tests.

**Why it looked like a database problem.** `/health` checks Postgres through the same pool,
so it timed out and blamed Postgres. Postgres showed ten idle connections that the service
still held but would never use.

**Fix.** The request no longer holds a connection across the model call. History is read and
the turn is written with short pool calls, which release the connection themselves.

**Guard.** With no connection held while waiting for the model, a slow or failing gateway
cannot tie up the pool, whatever happens on the error path.

**Signals that pointed at it.**
- `/health`: postgres "failed" while `pg_stat_activity` shows idle connections.
- `/extract` (no database) kept working; `/ask` hung.
- It only started after requests failed, and a restart cleared it.

**Lessons.**
- Acquire and release in one construct: `async with`, never two separate calls.
- Do not hold pooled connections across calls to another service.
- Test the error path of anything that acquires a resource.

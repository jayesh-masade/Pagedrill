# Postmortem: a cache without a timeout turned slow Redis into slow everything

**Impact.** p95 latency on `/ask` went from under 0.1 s to about 3 s while Redis was
degraded. Nothing failed outright; every request waited.

**Timeline.**
- Release 1.5.0 removed the 250 ms socket timeout from the Redis client, because it had caused
  cache misses during a failover test.
- A Redis node was replaced and replies became about 1.5 s slower.
- Each `/ask` makes two to four cache calls (corpus version, answer lookup, embedding lookup,
  writes). Each now waited the full 1.5 s.

**Root cause.** An optional dependency was called without a deadline. The cache was designed to
be best effort, with errors treated as a miss, but a slow reply is not an error: without a
timeout it is simply waited for. The timeout was the mechanism that made the cache optional.

**Fix.** The timeouts are back: a cache call that takes longer than 250 ms is a miss.

**Guard.** A small circuit breaker: after three consecutive cache failures the service skips
Redis for ten seconds. During an outage a request pays nothing for the cache instead of one
timeout per call, and `/health` reports the cache as degraded.

**Signals that pointed at it.**
- Traces: the pipeline spans were fast; the time was in the gaps between them.
- `/health` slow as well, and it only pings Postgres and Redis.
- Cache hit rate collapsed while latency rose.

**Lessons.**
- Every network call needs a timeout, most of all the optional ones.
- "Spurious misses" during a failover are the timeout working. Fix the cause, keep the limit.
- Give cache calls their own span so the time is not hidden in gaps.

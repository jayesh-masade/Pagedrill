# Postmortem: no timeout on gateway calls, so a brown-out became permanent

**Impact.** Every request that needed the model gateway hung until the load balancer cut it
off, and kept doing so after the gateway recovered. Only cached answers were served. The
service needed a restart.

**Timeline.**
- Release 1.5.0 removed the 10 s timeout from the gateway client because it cut off long
  generations. The reasoning was that the load balancer already limits requests to 60 s.
- During a gateway brown-out, about thirty chat completions were accepted and never answered.
- The client waits for ever. Twenty unanswered calls filled the gateway connection pool
  (limit 20). Every later call, including embeddings, waited for a free connection.
- The gateway recovered. The twenty stuck calls did not, so neither did the service.

**Root cause.** A call to another service without a deadline. The load balancer's limit ends
the caller's wait; it does not cancel the work, so each abandoned request left a stuck call
behind. Stuck calls accumulated until the connection limit made the failure total.

**Why `/health` stayed green.** It checks Postgres and Redis, not the gateway.

**Fix.** Gateway calls have a 10 s timeout per attempt again. A call that gets no reply fails,
frees its connection and is retried.

**Guard.** A total deadline of 15 s per gateway call, across all retries: no attempt is started
that cannot finish in time. A test asserts the timeout setting can never be `None`.

**Signals that pointed at it.**
- Cached answers fast, everything else hanging: the process was alive but starved.
- The gateway's own counters showed no incoming requests while the service was "busy".
- It began with a brown-out and survived the recovery; a restart cleared it.

**Lessons.**
- Every outbound call needs its own timeout. A limit somewhere upstream is not a timeout.
- Bounded pools turn leaks into outages. That is good: unbounded ones fail later and worse.
- If long generations need longer, raise the limit deliberately. Do not remove it.

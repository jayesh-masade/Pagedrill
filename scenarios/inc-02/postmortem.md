# Postmortem: retry storm against a rate-limited model gateway

**Impact.** More than half of `/ask` requests failed with 503 for as long as traffic exceeded
the provider's quota even briefly. The service sent several times more gateway calls than it
had user requests.

**Timeline.**
- Release 1.5.0 "simplified" the gateway client: a fixed 200 ms pause between attempts, up to
  eight attempts, no jitter, and the `Retry-After` header no longer read.
- Nothing happened while the provider had headroom.
- The provider began enforcing a per-second quota. The first burst over the quota was rejected.
- Every rejected call came back five times a second. Rejected calls count against the quota,
  so the retries alone kept the quota exhausted. New requests joined the storm.

**Root cause.** A retry policy that ignores the server's back-pressure signal. One short burst
over the limit turned into a self-sustaining overload: the system stayed down at a traffic level
it could serve comfortably.

**Fix.** Wait at least as long as `Retry-After` says, plus jitter so callers do not return in
lockstep. Without the header, back off exponentially with jitter. Four attempts, not eight.

**Guard.** Unit tests on the retry policy: the wait honours `Retry-After`, grows between
attempts, differs between calls, and the number of attempts is bounded. A retry budget or
circuit breaker in front of the gateway would be the next step.

**Signals that pointed at it.**
- Dashboard: attempts per call near 8, 429 share of gateway attempts near 100%.
- Traces: eight `llm.attempt` spans 200 ms apart, each with `http.status_code` 429.
- Logs: `llm_retry` lines with `delay_s: 0.2` regardless of what the gateway asked for.

**Lessons.**
- Retries multiply load exactly when the dependency has the least capacity.
- Honour `Retry-After`. Add jitter. Bound attempts. Watch attempts per call as a metric.
- "Recover faster from transient errors" is how retry storms get written.

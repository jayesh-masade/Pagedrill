# Postmortem: a synchronous call in the request path froze the service

**Impact.** While the model gateway was slow, every route answered in seconds, including
`/health`. The load balancer took instances out of rotation, which pushed more traffic onto the
rest. CPU was nearly idle throughout.

**Timeline.**
- Release 1.5.0 moved reranking from a local keyword scorer to the gateway's rerank model.
  The call was added inside `rerank()`, an ordinary function, using `httpx.post`.
- With a 2 ms gateway nobody could see a difference.
- The gateway got about 300 ms slower per call.
- Each `/ask` now held the event loop for 300 ms. A dozen concurrent requests queued behind
  one another, and `/health` queued with them.

**Root cause.** A blocking network call on the event loop. `rerank()` used to be pure
computation, so it was safe to call from async code. Adding I/O to it without making it
asynchronous meant the whole process waited whenever one request waited.

**Secondary symptom.** Some requests failed with `QueryCanceledError`. Postgres was healthy:
the service started a query, then sat in the frozen event loop before finishing the exchange,
and the 250 ms statement timeout expired on the server while it waited for the client.

**Fix.** Reranking goes through the async gateway client and is awaited, so requests wait for
the gateway concurrently and the loop stays free.

**Guard.** A watchdog task measures event loop lag, exports it as
`assist_event_loop_lag_seconds`, and logs `event_loop_blocked` when the loop stalls. A test
fails if the retrieval module contains a synchronous HTTP call or if `rerank` is not awaited.

**Signals that pointed at it.**
- `/health` latency tracked the latency of `/ask` instead of staying flat.
- Low CPU with high latency: waiting, not working.
- Traces: the `rerank` span took as long as the gateway delay, and concurrent requests'
  spans started one after another instead of overlapping.

**Lessons.**
- In async code, any function on the request path that does I/O must be awaited.
- A slow dependency should make requests slower, not the whole process unresponsive.
- Export event loop lag. It is the async equivalent of CPU saturation.

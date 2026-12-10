# Postmortem: a header cleanup made nginx buffer the answer stream

**Impact.** Streamed answers stopped typing out. Users saw an empty page for the full
generation time and then the whole answer. Nothing failed and total time was unchanged, so
only the time-to-first-token probe at the edge noticed.

**Timeline.**
- Release 1.4.1 added `X-Accel-Buffering: no` to `/ask/stream` so that proxies pass events
  through as they are produced.
- Release 1.5.0 removed "vendor-specific `X-` headers" from route handlers, including that one.
- nginx at the edge went back to its default for that response: buffer it. The edge also
  compresses responses, and a gzip stream emits nothing until enough input has collected or it
  is flushed. A short answer never fills it, so everything left at once when the upstream closed.
- Clients that do not ask for compression, such as plain curl, were unaffected, so quick manual
  checks looked fine.

**Root cause.** The header looked like decoration and was load-bearing. Nothing in the code
said why it was there, and no test covered it. The service itself kept streaming correctly,
which is why its own metrics, logs and traces showed nothing.

**Fix.** The header is back on the streaming response, with a comment that says what it does.

**Guard.** A test asserts the streaming response headers. The edge probe that caught this
should also run against every release before it ships.

**Signals that pointed at it.**
- Time to first token equal to total time at the edge, normal when calling the service directly.
- The changelog entry for 1.4.1 names the header and its purpose.

**Lessons.**
- Measure streaming where the user is, not where the server is.
- When a line of code exists because of another system, say so next to it and test it.
- "Tidy up" changes deserve the same review as features.

# Postmortem: every vector search waited 1.5 seconds first

**Impact.** Every question that was not served from the answer cache took about 1.5 seconds
longer. No errors, no wrong answers.

**Root cause.** Release 1.5.0 added `await asyncio.sleep(SEARCH_PACING_S)` (1.5 s) inside
`vector_search` in `assist/retrieval.py`, meant to keep searches out of the way of a nightly
reindex. It ran on every request, at all hours.

**Fix.** Remove the sleep.

**Signals that pointed at it.**
- Dashboard: p50 and p95 of `/ask` stepped up at the release; error rate stayed at zero.
- Jaeger: in every slow trace the `retrieve` bar is about 1.5 s long while `embed`, `rerank`
  and `llm.chat` take milliseconds. A constant, round delay is almost never the database.
- Changelog: "vector searches are paced".

**Lessons.**
- A dashboard tells you that requests are slow. A trace tells you which step is slow.
- Go from the span name to the code that opens that span.

# Postmortem: the ticket schema no longer accepted "critical"

**Impact.** Every ticket the model classified as `critical` was rejected with HTTP 502:
about one ticket in five, and exactly the ones that matter most. Other tickets and all
questions were unaffected, so the overall error rate stayed at a few percent.

**Root cause.** Release 1.5.0 "tidied" `TicketFields.severity` in `assist/extract.py` and
dropped `"critical"` from the allowed values. The model still (correctly) returns it, and
validation of the model's output then fails.

**Fix.** Allow `"critical"` again.

**Signals that pointed at it.**
- Prometheus, per route: `/extract` has a steady stream of 502s; `/ask` has none.
- `make eval`: the failing tickets are exactly the ones expected to be `critical`.
- Log: `extract_invalid` with `severity: Input should be 'low', 'medium' or 'high'`.

**Lessons.**
- An overall error rate hides a small route that fails often. Break it down by route.
- When only some requests fail, find what the failing ones have in common before reading code.
- A validation error message usually names the field and the allowed values. Read it fully.

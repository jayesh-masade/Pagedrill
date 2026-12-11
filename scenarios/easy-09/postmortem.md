# Postmortem: questions longer than 50 characters were refused

**Impact.** About 40% of questions, every one longer than 50 characters, were refused with
HTTP 422 and never answered. The error-rate alert stayed silent because it only counts 5xx.

**Root cause.** Release 1.5.0 lowered the `max_length` of the question from 2000 to 50 to
stop prompt stuffing, in `AskRequest` (`assist/rag.py`) and on the streaming route
(`assist/routes/ask.py`). Ordinary questions are 30 to 70 characters long.

**Fix.** Set `max_length` back to 2000 in both places.

**Signals that pointed at it.**
- `make eval`: the failures are all `HTTP 422`, and all are the longer questions.
- Response body: `String should have at most 50 characters`.
- Prometheus by status, or the `status` field of the request log: a steady rate of 422 on
  `/ask`. The dashboard's 5xx-only error panel showed nothing.

**Lessons.**
- A dashboard shows what someone chose to draw. "Error rate 0%" here meant "no 5xx".
- 4xx means the service rejected the request on purpose; 5xx means it failed. Check which.
- Reproduce one failing request by hand. Its response is the best clue you will get.

# Postmortem: the answer cache stopped storing anything

**Impact.** Every question went to the model, including repeats that used to be served from
the cache. Chat completions and token spend rose by about two thirds. Answers stayed correct.

**Root cause.** Release 1.5.0 lowered `answer_cache_ttl_s` in `assist/config.py` from 300 to
0. Redis rejects a value with a zero lifetime, so every cache write failed. The cache is
"best effort" by design: the failure is logged as a warning and the request carries on.

**Fix.** Set `answer_cache_ttl_s` back to 300.

**Signals that pointed at it.**
- Dashboard: on "Cache hit rate" the `answer` line fell to zero while `embedding` stayed high.
- The API response: `cached` is `false` even for a repeated question.
- Log: a `cache_error` warning with `cache: answer`, `op: set` for every answer.

**Lessons.**
- When a panel has several lines, the one that moved is the clue, and so is the one that did not.
- "Best effort" code hides failures from users and from error rates. Its warnings are the
  only place the failure shows.
- A cost alert is often a caching problem.

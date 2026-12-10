# Postmortem: cached answers outlived the documents they came from

**Impact.** For up to six hours after a policy update, the assistant answered affected
questions with the old policy. Customers were told the wrong refund window and maintenance day.

**Timeline.**
- Release 1.5.0 "simplified" the answer cache key and raised the time to live from 5 minutes
  to 6 hours, to improve the hit rate.
- The simplification removed the per-tenant corpus version from the key. That version is
  bumped on every ingest and was the only thing that invalidated cached answers.
- Updated policy documents were published. Questions asked earlier in the day kept being
  answered from the cache.

**Root cause.** Cache invalidation was implicit in the key, and the key was changed without
knowing that. Nothing failed: a stale answer is a perfectly valid cache hit. The eval did not
notice because it bypasses the cache.

**Fix.** The corpus version is part of the answer cache key again, so an ingest invalidates
every cached answer for that tenant.

**Guard.** The time to live is back to 5 minutes. If invalidation is ever lost again, the
damage is bounded to minutes instead of hours.

**Signals that pointed at it.**
- The response field `"cached": true` on a wrong answer.
- The same question with `use_cache: false` was right.
- The documents in Postgres already had the new text.

**Lessons.**
- Know what invalidates each cache before touching its key or its time to live.
- A higher hit rate is not a goal by itself; a hit on stale data is a wrong answer.
- Run part of the eval through the cache, the way users do.

# Postmortem: the answer cache served one tenant's answer to another

**Impact.** A partner user received an answer built from an internal SRE runbook, including
its document id and title. Any question previously asked in the `sre` tenant could be replayed
to the `partner` tenant. This is a cross-tenant data leak.

**Timeline.**
- Release 1.5.0 moved cache key construction into a helper, `_answer_cache_key`. The helper
  takes the corpus version, the question, top_k and the model names. The tenant was left out.
- The corpus version is a per-tenant counter. `sre` and `partner` had both been ingested once,
  so both were at version 1 and their keys collided. `docs` was at a different version, which
  is why the large tenant never showed it.
- An engineer asked a question in `sre`. A partner asked the same question minutes later and
  got the cached entry.

**Root cause.** A cache key that did not include everything the answer depends on. Retrieval
enforced tenant isolation; the cache sat in front of it and bypassed it.

**Fix.** The tenant is part of the cache key.

**Guard.** Each cached entry records the tenant it was computed for. On a hit the service
compares it with the requesting tenant and refuses to serve a mismatch, logging
`answer_cache_tenant_mismatch`. A wrong key can no longer become a leak.

**Signals that pointed at it.**
- `"cached": true` on the leaking response; correct sources with `use_cache: false`.
- Only tenants with equal corpus versions were affected.

**Lessons.**
- Anything in front of an authorization check must carry the same scope in its key.
- Test isolation with two tenants asking the same question, through the cache.
- Validate what comes out of a cache when a mistake would be a leak, not only a wrong answer.

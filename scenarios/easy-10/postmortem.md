# Postmortem: every search ran against the default knowledge base

**Impact.** Questions from the `sre` and `partner` tenants were answered from the main
product docs: wrong answers or "I don't know" for a quarter of the golden set. The `docs`
tenant was unaffected, and nothing returned an error.

**Root cause.** Release 1.5.0 added a `default_tenant` setting. In `_prepare`
(`assist/rag.py`) the search was changed to `tenant_id=settings.default_tenant`, which
ignores the tenant in the request. The default should only apply when a request names none.

**Fix.** `tenant_id=request.tenant_id or settings.default_tenant`.

**Signals that pointed at it.**
- `make eval`: the failures are exactly the `sre` and `partner` questions.
- The API response: sources for an `sre` question are `auth-...` and `api-...` documents.
- Jaeger: `retrieval.tenant_id = docs` on the `retrieve` span of a request that asked for `sre`.
- Log: every `retrieval` line says `tenant_id: docs`.

**Lessons.**
- When only some users are affected, the first question is what those users have in common.
- A span tag shows what the service actually did. Compare it with what the request asked for.
- Wrong answers do not raise the error rate. Only an eval or a user will tell you.

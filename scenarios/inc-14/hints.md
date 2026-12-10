## Hint 1
Reproduce it: ask the reported question as the partner tenant,
`curl -s localhost:8000/ask -H 'content-type: application/json' -d '{"question": "When is the first status page update posted during an incident?", "tenant_id": "partner"}'`,
and read the whole response. Then ask a question nobody has asked before in the same tenant
and compare the sources.

## Hint 2
The leaking response has `"cached": true`; with `"use_cache": false` the partner tenant gets
only `partner-` documents. Retrieval filters by tenant correctly. The answer was computed for
someone else and replayed. Work out what makes two requests share a cached answer
(`assist/rag.py`).

## Hint 3
`_answer_cache_key` builds the key from the corpus version, the question and the models. The
tenant is not in it, so the same question in two tenants whose corpus versions happen to be
equal maps to one entry. Add `tenant_id` to the key. For defence in depth, store the tenant in
the cached entry and refuse to serve an entry to a different tenant.

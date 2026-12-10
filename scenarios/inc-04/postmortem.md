# Postmortem: small tenants got too few search results after adding a vector index

**Impact.** Answers in small knowledge bases cited 0 to 2 sources instead of 5, and some
questions that had an answer in the knowledge base got "I don't know". Large tenants were fine.

**Timeline.**
- Release 1.5.0 added an HNSW index on `chunks.embedding` (migration 003).
- With three tenants on unrelated topics the results did not change.
- 45 regional partner workspaces were onboarded, each with FAQ pages on the same questions.
- For a question in the `partner` tenant, the 40 nearest vectors in the index now belonged
  almost entirely to other partner workspaces.

**Root cause.** Approximate index plus a filter. An HNSW scan produces a fixed number of
nearest candidates (`hnsw.ef_search`, default 40) over the whole table; `WHERE tenant_id = ...`
is applied to those candidates afterwards. If the tenant owns 2 of the 40, the query returns 2
rows, whatever the `LIMIT` says. No error, and it only shows for tenants that are a small part
of the index.

**Fix.** The search runs with `hnsw.iterative_scan = strict_order`, so the scan continues until
enough rows pass the filter.

**Guard.** Iterative scans stop at `hnsw.max_scan_tuples`. If fewer rows come back than the
tenant has, the service logs `retrieval_shortfall` and falls back to an exact, filter-first
search, so a short result is never served silently.

**Alternatives.** A partial index or partition per tenant; an exact search for small tenants.
Raising `hnsw.ef_search` only moves the cliff (its maximum is 1000). Dropping the index restores
correctness and is a fair mitigation, but is a rollback of the feature, not a fix.

**Signals that pointed at it.**
- `retrieve` span and `retrieval` log line: `returned` far below `requested` for small tenants.
- `make eval`: "short retrievals" above zero, failures only in `partner`.
- `EXPLAIN`: `Index Scan using chunks_embedding_hnsw_idx` with `Filter: (tenant_id = ...)`.

**Lessons.**
- An approximate index changes what `LIMIT k` means when there is a filter.
- Test retrieval with a realistic tenant mix, not one tenant.
- Alert on returned-versus-requested, not only on latency and errors.

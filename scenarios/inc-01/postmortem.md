# Postmortem: answer accuracy collapsed after the nightly refresh

**Impact.** Answer accuracy on the golden set fell from 100% to under 20%. Most questions got
"I don't know", some got a confidently wrong passage. No errors, no latency change.

**Timeline.**
- Release 1.5.0 split ingestion settings into their own block. The new
  `ingest_embedding_model` setting defaulted to `embed-english-small-v2`, while queries kept
  using `embedding_model` (`embed-english-small-v1`).
- Nothing changed at deploy time: the existing index was still built with v1.
- The nightly refresh re-ingested the corpus, replacing every vector with a v2 vector.
- From then on, v1 query vectors were compared with v2 document vectors.

**Root cause.** Two embedding models with the same dimension (384) but unrelated vector
spaces. pgvector happily computes cosine similarity between them, so there is no error:
similarity is near zero for every document and retrieval returns arbitrary passages.

**Why it was hard to see.** The deploy and the symptom were hours apart; the trigger was a
data job, not the release. Every infrastructure metric stayed green.

**Fix.** Ingestion uses `embedding_model`, the same setting as queries, and the corpus is
re-ingested.

**Guard.** Each chunk records the model that embedded it, and the service refuses to start
when the index contains vectors from a different model than the one it queries with. Changing
the model now requires a re-index, and forgetting it fails loudly at deploy time instead of
silently at query time.

**Signals that pointed at it.**
- `retrieve` span: `retrieval.similarity_scores` all near 0.0 instead of 0.6 to 0.95.
- `embed` span: `embedding.model` differs between `/ingest` and `/ask` traces.
- `ingest` log line: `"embedding_model": "embed-english-small-v2"`.

**Lessons.**
- Same dimension does not mean same space. Store the model name with the vectors.
- Derive ingest-time and query-time embedding configuration from one source.
- Run the eval after every index rebuild, not only after deploys.

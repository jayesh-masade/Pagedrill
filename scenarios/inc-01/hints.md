## Hint 1
Latency and error rate are fine, so requests are completing: the answers themselves are wrong.
Open a recent `POST /ask` trace in Jaeger and look at the `retrieve` span. Compare its
`retrieval.similarity_scores` with what a healthy system returns (top score around 0.8 to 0.9).

## Hint 2
Similarity near zero for every question means the query vector and the stored vectors are not
comparable at all. Find out what rewrote the index shortly before the alert, then compare the
`embed` span of a `POST /ingest` trace with the `embed` span of a `POST /ask` trace.

## Hint 3
Ingestion and query serving read different settings for the embedding model: see
`assist/config.py` and `assist/ingest.py`. Both models return 384-dimensional vectors, so
nothing errors. Make both paths use one model, re-ingest, and make the service refuse to serve
an index built with a different model than the one it queries with.

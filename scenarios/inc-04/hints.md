## Hint 1
Run `make eval` and look at the "short retrievals" line and at which knowledge bases fail. Then
open a `POST /ask` trace for the `partner` tenant and compare `retrieval.top_k` with
`retrieval.returned` on the `retrieve` span. The service log has the same numbers per request.

## Hint 2
The query asks for 20 rows and the tenant has 8, yet 0 to 2 come back. Run the search by hand
with `EXPLAIN` (the SQL is in `assist/retrieval.py`; any vector from the `chunks` table works as
the query vector) and see which index it uses and where the `tenant_id` condition is applied.

## Hint 3
The HNSW index scan returns only its nearest `hnsw.ef_search` candidates (40) across all
tenants, and the tenant filter is applied to those afterwards. A tenant that owns few of the
nearest vectors gets few rows. pgvector 0.8 can keep scanning until enough rows pass the filter:
`SET LOCAL hnsw.iterative_scan = strict_order` in the same transaction as the search. Dropping
the index also restores correct results, but gives up the reason it was added.

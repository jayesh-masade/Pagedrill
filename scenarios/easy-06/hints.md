## Hint 1
The traceback ends in `asyncpg.exceptions.QueryCanceledError: canceling statement due to
statement timeout`, and the frame above it is `vector_search` in `assist/retrieval.py`.
Postgres did not crash: it was asked to give up on any statement that runs longer than
some limit, and it did. So either the query got slow, or the limit got short. Which one?

## Hint 2
In Jaeger, the `retrieve` step of a healthy trace from before the release succeeds in 30 to
50 ms. That is a fast query, and nothing about the data changed. So the query did not get
slower: the limit must now be shorter than those 30 to 50 ms.
Search for where the service sets it: `grep -rn "statement_timeout" workspace/assist/`.

## Hint 3
`workspace/assist/config.py` has `db_statement_timeout_ms: int = 10`. Release 1.5.0 lowered
it from 250. The vector search needs 30 to 50 ms, so every search is cancelled. Set it back
to `250`, then `lab ship`.

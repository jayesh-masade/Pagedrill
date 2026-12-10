## Hint 1
Open a `POST /ask` trace. The `retrieve` span returns 20 candidates with a top similarity
around 0.9, and the `rerank` span keeps 5 with a healthy top score. Now look at the `sources`
in the response for the same question: how many are there, and is the best-ranked document
among them?

## Hint 2
Retrieval and reranking pick the right passage, and then it goes missing before the prompt is
built. Between `rerank` and the model call, `_prepare` in `assist/rag.py` passes the passages
through `fit_to_budget` (`assist/prompts.py`). Check which passages it removes when the
context is over budget, and how often that happens with the new budget.

## Hint 3
`fit_to_budget` removes passages with `kept.pop(0)`, which drops the first one. The list is
ordered best first, so it throws away the most relevant passage and keeps the least relevant.
With the budget lowered to 220 tokens, five passages rarely fit, so this happens on most
requests. Drop from the end instead, always keep the best passage, and restore the test that
pinned that behaviour.

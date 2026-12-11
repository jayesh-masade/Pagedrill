## Hint 1
In Jaeger, open any `POST /ask` trace that took more than a second and compare the bars.
Three of the steps take a few milliseconds each. One takes about 1.5 seconds, every time.
The name on that bar is the name of the step.

## Hint 2
The slow bar is `retrieve`. That span is opened in `workspace/assist/retrieval.py`, in the
function `vector_search` (look for `start_as_current_span("retrieve")`). Read the lines inside
it from top to bottom. A healthy database query here takes a few milliseconds, so what else
is in there?

## Hint 3
`vector_search` calls `await asyncio.sleep(SEARCH_PACING_S)` before every query, and
`SEARCH_PACING_S` is 1.5 seconds. Release 1.5.0 added it as "pacing". Delete that line (and
the constant and the `asyncio` import, which nothing else uses), then `lab ship`.

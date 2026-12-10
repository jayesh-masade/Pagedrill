## Hint 1
`/health` does almost nothing, yet it takes seconds while traffic is flowing. Run `lab load 10`
and compare `/health` latency during the load with `curl -w '%{time_total}\n' -o /dev/null -s
localhost:8000/health` when the service is idle. CPU is low, so the process is waiting, not working.
You will also see a few statement timeouts from Postgres in the log. They are a consequence of
the same problem, not a second one.

## Hint 2
In an asyncio service every request shares one event loop. If one request makes the loop wait,
all the others wait with it. Open a `POST /ask` trace and look at which span takes about as long
as the gateway's extra latency, then read the code behind that span and ask whether it yields to
the event loop while it waits.

## Hint 3
`rerank()` in `assist/retrieval.py` is a plain function that calls `httpx.post(...)`, a
synchronous HTTP call, from inside the async request path. While it waits for the gateway the
event loop is stuck. Make the call asynchronous (the gateway client in `assist/llm.py` already
has an async client with retries) and await it. Removing the rerank call also unfreezes the
service, but drops the feature.

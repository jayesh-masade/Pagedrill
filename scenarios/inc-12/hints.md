## Hint 1
Cached answers and `/health` work, so the process is alive. Everything that needs the model
gateway hangs, including embeddings for a question that has not been asked before. Check what
the gateway is seeing right now: `curl -s localhost:8001/admin/stats`. Then restart the service
and try again.

## Hint 2
After a restart it works, until some gateway calls go unanswered again
(`curl -X POST localhost:8001/admin/faults -H 'content-type: application/json' -d '{"scope": "chat", "hang_next": 30}'`
then `lab load 5`). The gateway client allows 20 connections at a time. Think about what
happens to a connection whose request never gets a reply, and what would normally end it.

## Hint 3
`llm_timeout_s` in `assist/config.py` is `None`, so the HTTP client waits for ever. Each
unanswered call keeps one of the 20 gateway connections; once 20 are stuck, every later call
queues behind them, also for ever. The load balancer's 60 s limit ends the user's request, not
the service's call. Give gateway calls a timeout again, and ideally a total deadline across
retries so one request cannot wait 4 x 10 s.

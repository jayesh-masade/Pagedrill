## Hint 1
Open a slow `POST /ask` trace in Jaeger and add up the `embed`, `retrieve`, `rerank` and
`llm.chat` spans. They are fast. Most of the request's time is in the gaps where no span is
running. Work out which calls happen in those gaps (`assist/rag.py`, `assist/retrieval.py`).

## Hint 2
The gaps are cache calls. Redis is slow right now, and a cache is supposed to be optional: the
service is designed to treat a cache problem as a miss. Read `assist/cache.py` and ask how long
each call is allowed to wait for Redis.

## Hint 3
The Redis client in `assist/cache.py` is created without `socket_timeout` and
`socket_connect_timeout`, so every cache call waits as long as Redis takes, several times
per request. Put the timeouts back (`redis_timeout_s`, 250 ms). Better still, stop calling
Redis for a few seconds after repeated failures so a sick cache costs nothing.

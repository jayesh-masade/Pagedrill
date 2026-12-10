## Hint 1
Ask one of the questions yourself, for example
`curl -s localhost:8000/ask -H 'content-type: application/json' -d '{"question": "For how many days are sync logs kept?"}'`,
and read the whole response, not only the answer. Then read the document it cites in the
database: `SELECT body FROM documents WHERE id = 'cli-05'`.

## Hint 2
The response says `"cached": true`, and the same question with `"use_cache": false` gives the
new answer. So retrieval and the model are fine; an answer from before the update is being
replayed. Find out what is supposed to make cached answers go away when documents change, and
whether it still does (`assist/rag.py`, `assist/cache.py`, `assist/ingest.py`).

## Hint 3
Every ingest bumps a per-tenant corpus version in Redis, and the answer cache key used to
include that version, so an ingest made all older answers unreachable. Release 1.5.0 took the
version out of the key in `answer_question` and raised the time to live to six hours. Put the
corpus version back in the key, and bring the time to live back down so that any future
invalidation mistake is bounded to minutes.

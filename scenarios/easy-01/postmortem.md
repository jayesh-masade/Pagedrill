# Postmortem: a renamed setting was still read under its old name

**Impact.** Every `POST /ask` and `GET /ask/stream` request failed with HTTP 500 from the
moment release 1.5.0 went out.

**Root cause.** The release renamed `default_top_k` to `retrieval_top_k` in
`assist/config.py`. `assist/rag.py` still read `settings.default_top_k` in two places, so
every question raised `AttributeError` before any work was done.

**Fix.** Read `settings.retrieval_top_k` in both places.

**Signals that pointed at it.**
- Dashboard: the 5xx line on "Error rate" at 100%, while latency stayed low (the requests
  fail immediately).
- Log: an `ERROR` line with a traceback ending in
  `AttributeError: 'Settings' object has no attribute 'default_top_k'`, with the file and line.
- Changelog: the rename is the first item of the release.

**Lessons.**
- An HTTP 500 almost always has a traceback in the log. Go there first and read it bottom-up.
- `/health` being green only says the process is up, not that requests work.

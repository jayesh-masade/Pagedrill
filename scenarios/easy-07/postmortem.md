# Postmortem: the gateway timeout was shorter than the provider's response time

**Impact.** While the model provider was slow (about 0.4 s per completion), every `POST /ask`
and `POST /extract` request failed with HTTP 504 after 2 to 3 seconds.

**Root cause.** Release 1.5.0 lowered `llm_timeout_s` in `assist/config.py` from 10 s to
0.3 s. That was harmless while completions took milliseconds. Once the provider needed
0.4 s, every attempt was abandoned at 0.3 s, retried three more times with a pause in
between, and then failed. The retries made a slow provider into four times the load and no
answers.

**Fix.** Set `llm_timeout_s` back to 10 s. Requests take about 0.4 s while the provider is
slow, and succeed on the first attempt.

**Signals that pointed at it.**
- Response: 504 `model gateway timed out`, always after 2 to 3 s.
- Jaeger: four `llm.attempt` spans per call, each about 0.3 s, each tagged
  `llm.retry.outcome = timeout`.
- Dashboard: "Model API attempts per call" went from 1 to 4 for chat.
- Log: `llm_retry` warnings with `outcome: timeout`, then `llm_failed`.

**Lessons.**
- A timeout must be longer than the slow-but-normal case, or it turns slowness into an outage.
- Retries multiply load. When every attempt fails the same way, retrying cannot help.
- Two things changed here (the release, then the provider). Either alone was harmless.

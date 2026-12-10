## Hint 1
Look at the dashboard panels "Model API attempts per call" and "Error rate and upstream 429 rate",
then open a failing `POST /ask` trace. Count the `llm.attempt` spans and look at how far apart
they are.

## Hint 2
The gateway tells callers when to come back: every 429 carries a `Retry-After` header. Compare
that with the gaps between attempts. Then think about what the gateway sees when every caller
behaves this way at once, given that rejected requests also count against the quota.

## Hint 3
`assist/llm.py` waits a short fixed time between attempts, ignores `Retry-After`, adds no jitter
and tries eight times. Honour `Retry-After`, back off exponentially with jitter otherwise, and
keep the number of attempts small. `tests/test_llm.py` currently asserts the fixed pause.

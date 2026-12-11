## Hint 1
The trace shows four `llm.attempt` bars with pauses between them. The service tried the
same model call four times. Each attempt has the tag `llm.retry.outcome = timeout`, and each
one lasted almost exactly the same time. Read that duration off the bars.

## Hint 2
Every attempt is given up after 0.3 s. The provider needs about 0.4 s to answer today. So
no attempt can ever succeed: the service waits 0.3 s, gives up, pauses, and tries again,
four times, then returns 504. The 0.3 s is the service's own patience. Find it:
`grep -rn "timeout" workspace/assist/config.py`.

## Hint 3
`workspace/assist/config.py` has `llm_timeout_s: float = 0.3`. Release 1.5.0 lowered it from
10 seconds. Set it back to `10.0`, then `lab ship`. Requests will take about 0.4 s while the
provider is slow, which is fine.

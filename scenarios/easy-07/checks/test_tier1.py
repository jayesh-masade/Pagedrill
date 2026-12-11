"""With the provider as slow as during the incident, questions succeed on the first attempt."""
import statistics

from lab import checks

PROVIDER_LATENCY_MS = 400
MAX_MEDIAN_S = 1.0


def test_questions_succeed_while_the_provider_is_slow():
    cases = checks.holdout()[:12]
    checks.mock_reset()
    checks.mock_faults(scope="chat", latency_ms=PROVIDER_LATENCY_MS)
    try:
        results = checks.load_test(checks.ask_requests(cases), concurrency=3)
        chat_calls = len(checks.mock_requests("chat"))
    finally:
        checks.mock_reset()
    failed = sum(result.status != 200 for result in results)
    assert failed == 0, f"{failed} of {len(results)} questions failed while the provider took 0.4 s"
    median = statistics.median(result.seconds for result in results)
    assert median <= MAX_MEDIAN_S, f"median latency is {median:.2f} s with a 0.4 s provider"
    assert chat_calls == len(cases), f"{chat_calls} model calls were made for {len(cases)} questions"

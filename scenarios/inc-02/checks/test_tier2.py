"""Tier 2: the client honours Retry-After and does not retry in lockstep."""
from collections import defaultdict

from lab import checks

RETRY_AFTER_S = 2
CALLS = 8


def test_retries_wait_for_retry_after_and_are_jittered():
    checks.mock_reset()
    checks.mock_faults(scope="chat", fail_next=CALLS, retry_after_s=RETRY_AFTER_S)
    results = checks.load_test(checks.ask_requests(checks.holdout()[:CALLS]), concurrency=CALLS)
    assert all(result.status == 200 for result in results), [result.status for result in results]

    attempts = defaultdict(list)
    for request in checks.mock_requests("chat"):
        attempts[request["key"]].append(request["t"])
    gaps = [times[1] - times[0] for times in attempts.values() if len(times) >= 2]
    assert len(gaps) == CALLS, f"expected {CALLS} retried calls, saw {len(gaps)}"

    assert min(gaps) >= RETRY_AFTER_S - 0.05, f"retried after {min(gaps):.2f}s, gateway asked for {RETRY_AFTER_S}s"
    assert max(gaps) - min(gaps) >= 0.03, f"all retries waited the same time ({min(gaps):.3f}s to {max(gaps):.3f}s)"

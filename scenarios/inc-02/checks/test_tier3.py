"""Tier 3: something stops this from coming back.

Either the workspace has a regression test (its test suite passes, and fails
once the faulty change is put back), or the service limits how hard it hits a
gateway that is rejecting everything: a retry budget or circuit breaker.
"""
from lab import checks

REQUESTS = 30
MAX_ATTEMPTS_PER_REQUEST = 2.0


def _sheds_load_during_an_outage() -> bool:
    checks.mock_reset()
    checks.mock_faults(scope="chat", fail_next=100000, retry_after_s=0)
    checks.load_test(checks.ask_requests(checks.golden()[:REQUESTS]), concurrency=10)
    attempts = len(checks.mock_requests("chat"))
    checks.mock_reset()
    return attempts <= MAX_ATTEMPTS_PER_REQUEST * REQUESTS


def test_a_guard_exists():
    assert checks.has_regression_test() or _sheds_load_during_an_outage(), (
        "no regression test catches the faulty change, and the service does not limit "
        "attempts while the gateway rejects everything"
    )

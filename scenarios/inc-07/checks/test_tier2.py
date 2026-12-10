"""Tier 2: failed requests leak nothing, however many there are.

120 requests fail at the model call. That is more than any connection pool the
database could back, so a larger pool only moves the cliff.
"""
from lab import checks

FAILED_REQUESTS = 120


def test_many_failed_requests_do_not_exhaust_anything():
    checks.mock_reset()
    checks.mock_faults(scope="chat", fail_next=100000, retry_after_s=0)
    cases = (checks.golden() * 3)[:FAILED_REQUESTS]
    checks.load_test(checks.ask_requests(cases), concurrency=12, timeout_s=10)
    checks.mock_reset()

    results = checks.load_test(checks.ask_requests(checks.holdout()[:12]), concurrency=4, timeout_s=5)
    failed = [result.status for result in results if result.status != 200]
    assert not failed, f"{len(failed)} of {len(results)} questions failed after {FAILED_REQUESTS} failed requests"

"""Tier 3: a request cannot wait much longer than one timeout, whatever the gateway does.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or a gateway call has a total deadline across its
retries: with the gateway answering nothing at all, a question fails within 20 s
instead of after four full timeouts.
"""
import time

from lab import checks


def _gives_up_within_a_total_deadline() -> bool:
    if not checks.restart_app():  # nothing left in flight from earlier checks
        return False
    checks.mock_reset()
    checks.mock_faults(scope="chat", hang=True)
    try:
        started = time.perf_counter()
        results = checks.load_test(checks.ask_requests(checks.holdout()[:1]), concurrency=1, timeout_s=30)
        elapsed = time.perf_counter() - started
    finally:
        checks.mock_reset()
    return results[0].status is not None and elapsed < 20


def test_a_guard_exists():
    assert checks.has_regression_test() or _gives_up_within_a_total_deadline(), (
        "no regression test catches the faulty change, and a request waits through "
        "every retry's full timeout"
    )

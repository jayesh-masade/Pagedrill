"""Tier 2: a gateway call that gets no reply is given up on and retried."""
import time

from lab import checks


def test_one_unanswered_call_does_not_hold_the_request_forever():
    assert checks.restart_app(), "service did not start"  # nothing left in flight from earlier checks
    checks.mock_reset()
    checks.mock_faults(scope="chat", hang_next=1)
    started = time.perf_counter()
    results = checks.load_test(checks.ask_requests(checks.holdout()[:1]), concurrency=1, timeout_s=25)
    elapsed = time.perf_counter() - started
    assert results[0].status == 200, f"status {results[0].status} after {elapsed:.0f}s"
    assert elapsed < 15, f"the request took {elapsed:.0f}s"
    assert len(checks.mock_requests("chat")) == 2, "expected the unanswered call to be retried once"

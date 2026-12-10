"""Tier 1: after a gateway brown-out ends, the service answers again without a restart."""
import time

from lab import checks

RECOVERY_S = 90


def test_service_recovers_after_unanswered_gateway_calls():
    assert checks.restart_app(), "service did not start"  # nothing left in flight from earlier checks
    checks.mock_reset()
    checks.mock_faults(scope="chat", hang_next=40)
    checks.load_test(checks.ask_requests(checks.golden()[:30]), concurrency=15, timeout_s=3)  # users give up

    deadline = time.monotonic() + RECOVERY_S
    statuses = []
    while time.monotonic() < deadline and 200 not in statuses:
        results = checks.load_test(checks.ask_requests(checks.holdout()[:1]), concurrency=1, timeout_s=10)
        statuses.append(results[0].status)
    assert 200 in statuses, f"no question was answered within {RECOVERY_S}s of the brown-out (saw {statuses})"

    results = checks.load_test(checks.ask_requests(checks.holdout()[1:11]), concurrency=5, timeout_s=10)
    assert all(result.status == 200 for result in results), [result.status for result in results]

"""Tier 1: the service works again after a burst of failed model calls."""
import httpx

from lab import checks


def test_service_recovers_after_a_gateway_outage():
    checks.mock_reset()
    checks.mock_faults(scope="chat", fail_next=80, retry_after_s=0)
    checks.load_test(checks.ask_requests(checks.golden()[:20]), concurrency=4, timeout_s=5)  # the outage
    checks.mock_reset()  # the gateway recovers

    results = checks.load_test(checks.ask_requests(checks.holdout()[:12]), concurrency=4, timeout_s=5)
    failed = [result.status for result in results if result.status != 200]
    assert not failed, f"{len(failed)} of {len(results)} questions failed after the gateway recovered"
    assert httpx.get(f"{checks.APP_URL}/health", timeout=5).status_code == 200

"""Tier 1: a burst of traffic against the rate-limited gateway is served again."""
from lab import checks

MIN_SUCCESS_RATE = 0.9


def test_burst_of_questions_succeeds_under_the_provider_quota():
    results = checks.load_test(checks.ask_requests(checks.golden()), concurrency=6)
    succeeded = sum(result.status == 200 for result in results)
    assert succeeded / len(results) >= MIN_SUCCESS_RATE, f"{succeeded}/{len(results)} requests succeeded"

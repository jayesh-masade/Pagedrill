"""Tier 2: cache calls are bounded, and the cache is still used when Redis is healthy.

Redis is made to accept connections and then never reply. A service whose cache
calls have a deadline still answers; one without waits forever. Then the fault is
removed and a repeated question must come from the cache again, which rules out
"fixing" the problem by not caching.
"""
from lab import checks


def test_a_silent_redis_does_not_hold_requests_and_caching_still_works():
    checks.remove_toxic("redis", "slow_cache")
    checks.set_toxic("redis", "silent_cache", "timeout", {"timeout": 0})
    try:
        results = checks.load_test(checks.ask_requests(checks.holdout()[:8]), concurrency=4, timeout_s=8)
    finally:
        checks.remove_toxic("redis", "silent_cache")
    statuses = [result.status for result in results]
    assert all(status == 200 for status in statuses), f"with Redis silent: {statuses}"
    assert max(result.seconds for result in results) < 4.0

    assert checks.restart_app(), "service did not restart"  # fresh connections to a healthy Redis
    question = {"question": "How many concurrent backfills can a workspace run?"}
    first, second = (checks.ask(**question, use_cache=True).json() for _ in range(2))
    assert first["cached"] is False and second["cached"] is True, "the answer cache is no longer used"

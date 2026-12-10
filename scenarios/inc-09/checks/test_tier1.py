"""Tier 1: questions are answered at normal speed while Redis is slow."""
from lab import checks

MAX_P95_S = 2.0


def test_questions_are_fast_while_redis_is_slow():
    results = checks.load_test(checks.ask_requests(checks.holdout()[:12]), concurrency=4)
    failed = [result.status for result in results if result.status != 200]
    assert not failed, f"{len(failed)} of {len(results)} questions failed"
    p95 = checks.percentile([result.seconds for result in results], 0.95)
    assert p95 <= MAX_P95_S, f"p95 latency was {p95:.1f}s with slow Redis"

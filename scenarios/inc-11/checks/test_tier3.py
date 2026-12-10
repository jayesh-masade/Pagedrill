"""Tier 3: a lost invalidation can only do limited damage.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or cached answers expire within 15 minutes, so
stale answers are bounded even if invalidation breaks again.
"""
from lab import checks

MAX_TTL_S = 900


def _cached_answers_expire_soon() -> bool:
    checks.ask("How long does the free trial last?", use_cache=True)
    keys = checks.redis("--scan", "--pattern", "answer:*").split()
    if not keys:
        return False
    ttls = [int(checks.redis("TTL", key)) for key in keys]
    return all(0 < ttl <= MAX_TTL_S for ttl in ttls)


def test_a_guard_exists():
    assert checks.has_regression_test() or _cached_answers_expire_soon(), (
        "no regression test catches the faulty change, and cached answers live longer than 15 minutes"
    )

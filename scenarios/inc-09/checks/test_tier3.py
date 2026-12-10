"""Tier 3: a sick cache costs requests nothing, not one timeout per call.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service stops calling Redis for a while
after repeated failures: with Redis silent, requests soon run as fast as if
there were no cache at all.
"""
import statistics
import time

from lab import checks


def _stops_waiting_for_a_dead_cache() -> bool:
    checks.remove_toxic("redis", "slow_cache")
    checks.set_toxic("redis", "silent_cache", "timeout", {"timeout": 0})
    try:
        durations = []
        for case in checks.golden()[:12]:
            started = time.perf_counter()
            if checks.ask(case["question"], tenant_id=case["tenant_id"]).status_code != 200:
                return False
            durations.append(time.perf_counter() - started)
    finally:
        checks.remove_toxic("redis", "silent_cache")
    return statistics.median(durations[6:]) < 0.3


def test_a_guard_exists():
    assert checks.has_regression_test() or _stops_waiting_for_a_dead_cache(), (
        "no regression test catches the faulty change, and every request still waits "
        "for a cache that is not answering"
    )

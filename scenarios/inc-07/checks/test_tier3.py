"""Tier 3: the model gateway can no longer starve the connection pool.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or requests do not hold a database connection
while they wait for the model: with a slow gateway, twice as many concurrent
questions as there are pooled connections still finish together.
"""
import time

from lab import checks

CONCURRENT = 20  # the pool has 10 connections
GATEWAY_DELAY_MS = 1500


def _pool_is_free_while_the_model_is_slow() -> bool:
    checks.mock_reset()
    checks.mock_faults(scope="chat", latency_ms=GATEWAY_DELAY_MS)
    try:
        started = time.perf_counter()
        results = checks.load_test(checks.ask_requests(checks.golden()[:CONCURRENT]), concurrency=CONCURRENT)
        elapsed = time.perf_counter() - started
    finally:
        checks.mock_reset()
    return all(result.status == 200 for result in results) and elapsed < 2.4


def test_a_guard_exists():
    assert checks.has_regression_test() or _pool_is_free_while_the_model_is_slow(), (
        "no regression test catches the faulty change, and requests hold a database "
        "connection while waiting for the model"
    )

"""Tier 2: requests wait for the gateway concurrently, and reranking still uses the gateway.

The gateway is made slower still (one second per call). If each request holds
the event loop while it waits, eight requests take eight seconds or more for
the rerank step alone; if they wait concurrently they finish together.
"""
import time

from lab import checks

GATEWAY_DELAY_MS = 1000
REQUESTS = 8


def test_slow_gateway_calls_do_not_queue_behind_each_other():
    checks.set_toxic("mockllm", "gateway_latency", "latency", {"latency": GATEWAY_DELAY_MS, "jitter": 0}, stream="upstream")
    checks.mock_reset()
    results = []
    requests = checks.ask_requests(checks.holdout()[:REQUESTS])
    started = time.perf_counter()
    latencies = checks.health_latencies_during(
        lambda: results.extend(checks.load_test(requests, concurrency=REQUESTS))
    )
    elapsed = time.perf_counter() - started

    assert all(result.status == 200 for result in results), [result.status for result in results]
    reranks = len(checks.mock_requests("rerank"))
    assert reranks >= REQUESTS, f"only {reranks} rerank calls reached the gateway for {REQUESTS} questions"
    assert elapsed < 6.0, f"{REQUESTS} concurrent questions took {elapsed:.1f}s with a 1 s gateway delay"
    p95 = checks.percentile(latencies, 0.95)
    assert p95 <= 0.25, f"/health p95 was {p95:.2f}s while questions were waiting for the gateway"

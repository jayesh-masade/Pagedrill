"""Tier 1: /health stays responsive while the service handles traffic and the gateway is slow."""
from lab import checks

MAX_HEALTH_P95_S = 0.25


def test_health_stays_fast_under_load():
    results = []
    requests = checks.ask_requests(checks.golden()[:36])
    latencies = checks.health_latencies_during(lambda: results.extend(checks.load_test(requests, concurrency=12)))

    failed = [result.status for result in results if result.status != 200]
    assert not failed, f"{len(failed)} of {len(results)} questions failed"
    p95 = checks.percentile(latencies, 0.95)
    assert p95 <= MAX_HEALTH_P95_S, f"/health p95 was {p95:.2f}s during the load ({len(latencies)} probes)"

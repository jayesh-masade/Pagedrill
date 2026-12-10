"""Tier 3: a short result cannot be served silently.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service still returns full results when
the index's own tuning works against it: database-wide defaults that make an
index scan give up early. A fix that relies on those defaults being friendly
fails; one that pins what it needs, or falls back to an exact search, passes.
"""
from lab import checks

HOSTILE_DEFAULTS = (
    "ALTER DATABASE assist SET hnsw.ef_search = 10;"
    "ALTER DATABASE assist SET hnsw.iterative_scan = off;"
    "ALTER DATABASE assist SET hnsw.max_scan_tuples = 20;"
)


def _full_results_despite_hostile_index_settings() -> tuple[bool, str]:
    checks.psql("LOAD 'vector'; " + HOSTILE_DEFAULTS)
    try:
        if not checks.restart_app():
            return False, "service did not start"
        cases = [case for case in checks.golden() + checks.holdout() if case["tenant_id"] in ("partner", "sre")]
        report = checks.evaluate(cases)
        short = sum(result.sources < 5 for result in report.cases)
        if short:
            return False, f"{short} of {len(cases)} answers in small knowledge bases had fewer than 5 sources"
        if report.accuracy < 0.9:
            return False, f"accuracy {report.accuracy:.0%} in small knowledge bases"
        return True, ""
    finally:
        checks.psql("ALTER DATABASE assist RESET ALL;")


def test_a_guard_exists():
    if checks.has_regression_test():
        return
    guarded, reason = _full_results_despite_hostile_index_settings()
    assert guarded, f"no regression test catches the faulty change, and with unfriendly index defaults: {reason}"

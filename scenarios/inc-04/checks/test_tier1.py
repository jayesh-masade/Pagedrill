"""Tier 1: small knowledge bases get full results and correct answers again."""
from lab import checks

MIN_ACCURACY = 0.9
EXPECTED_SOURCES = 5


def test_small_tenants_get_five_sources_and_answers_are_correct():
    report = checks.evaluate(checks.golden() + checks.holdout())
    cases = checks.golden() + checks.holdout()
    short = [
        (case["tenant_id"], result.sources)
        for case, result in zip(cases, report.cases)
        if case["tenant_id"] in ("partner", "sre") and result.sources < EXPECTED_SOURCES
    ]
    assert not short, f"{len(short)} answers in small knowledge bases had fewer than {EXPECTED_SOURCES} sources"
    accuracy = report.accuracy
    assert accuracy >= MIN_ACCURACY, f"accuracy {accuracy:.0%}"

"""Tier 2: when the context has to be trimmed, the best passages are the ones that stay.

The service is restarted with a context budget that fits about two passages.
Answers must still be right, which they only are if trimming keeps the top of
the ranking. Raising the budget again without fixing the trimming does not pass.
"""
from lab import checks

MIN_ACCURACY = 0.9


def test_answers_stay_correct_with_a_tight_context_budget():
    assert checks.restart_app({"ASSIST_CONTEXT_TOKEN_BUDGET": "130"}), "service did not start"
    report = checks.evaluate(checks.golden() + checks.holdout())
    assert report.accuracy >= MIN_ACCURACY, f"accuracy {report.accuracy:.0%} with a budget of 130 tokens"
    assert max(case.sources for case in report.cases) <= 3, "the context budget is not applied"

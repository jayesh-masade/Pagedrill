"""Tier 3: trimming from the wrong end cannot come back unnoticed.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service refuses to start with a context
budget too small to hold a single passage.
"""
from lab import checks


def _rejects_a_hopeless_budget_at_startup() -> bool:
    return not checks.restart_app({"ASSIST_CONTEXT_TOKEN_BUDGET": "5"})


def test_a_guard_exists():
    assert checks.has_regression_test() or _rejects_a_hopeless_budget_at_startup(), (
        "no regression test catches the faulty change, and the service starts with "
        "ASSIST_CONTEXT_TOKEN_BUDGET=5"
    )

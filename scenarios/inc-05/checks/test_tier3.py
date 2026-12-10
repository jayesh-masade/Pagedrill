"""Tier 3: the same mistake cannot be shipped again unnoticed.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service refuses to start with an output
budget that cannot hold a ticket extraction.
"""
from lab import checks


def _rejects_a_hopeless_budget_at_startup() -> bool:
    return not checks.restart_app({"ASSIST_EXTRACT_MAX_TOKENS": "16"})


def test_a_guard_exists():
    assert checks.has_regression_test() or _rejects_a_hopeless_budget_at_startup(), (
        "no regression test catches the faulty change, and the service starts with "
        "ASSIST_EXTRACT_MAX_TOKENS=16"
    )

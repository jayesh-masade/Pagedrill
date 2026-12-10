"""Tier 3: a regression test ties the prompt to the response model.

The workspace's test suite must pass, and fail once the faulty change is put back.
Drift between a prompt and a schema cannot be probed from outside, so a test is the guard.
"""
from lab import checks


def test_a_regression_test_exists():
    assert checks.has_regression_test(), "no test in workspace/tests fails when the faulty change is put back"

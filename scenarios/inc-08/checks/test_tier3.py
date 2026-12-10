"""Tier 3: a regression test pins the prompt.

The workspace's test suite must pass, and fail once the faulty change is put back.
For a prompt regression there is no runtime guard to probe from outside, so a
test is the guard.
"""
from lab import checks


def test_a_regression_test_exists():
    assert checks.has_regression_test(), "no test in workspace/tests fails when the faulty prompt change is put back"

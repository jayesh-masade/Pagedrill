"""Tier 3: a regression test covers the streaming response.

The workspace's test suite must pass, and fail once the faulty change is put back.
The buffering happens in a proxy outside the service, so a test is the guard.
"""
from lab import checks


def test_a_regression_test_exists():
    assert checks.has_regression_test(), "no test in workspace/tests fails when the faulty change is put back"

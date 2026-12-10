"""Tier 2: the root cause is fixed, not worked around.

Assert on behaviour that only the real fix produces, for example what the
service sends to the model API (`checks.mock_requests()`, `checks.mock_stats()`).
"""
from lab import checks


def test_root_cause_is_fixed():
    checks.mock_reset()
    assert checks.ask("How long does the free trial last?").status_code == 200
    assert checks.mock_requests("chat")

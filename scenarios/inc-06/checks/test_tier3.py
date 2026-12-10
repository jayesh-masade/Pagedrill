"""Tier 3: a blocked event loop would be noticed next time.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service exports an event loop lag metric
on /metrics (any metric whose name mentions both the loop and lag or blocking).
"""
import re

from lab import checks

LOOP_LAG_METRIC = re.compile(r"^(\w*(loop\w*(lag|block|delay)|(lag|block|delay)\w*loop)\w*)[{ ]", re.MULTILINE)


def _exports_event_loop_lag() -> bool:
    return bool(LOOP_LAG_METRIC.search(checks.metrics_text()))


def test_a_guard_exists():
    assert checks.has_regression_test() or _exports_event_loop_lag(), (
        "no regression test catches the faulty change, and /metrics has no event loop lag metric"
    )

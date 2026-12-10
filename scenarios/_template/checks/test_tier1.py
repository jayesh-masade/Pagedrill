"""Tier 1: the symptom is gone (an eval or load-test threshold is met).

Checks drive the service as a black box through `lab.checks`. Keep thresholds
here, and prefer `checks.holdout()` over the visible golden set.
"""
from lab import checks


def test_symptom_is_gone():
    accuracy = checks.accuracy(checks.holdout())
    assert accuracy >= 0.9, f"held-out accuracy {accuracy:.0%}"

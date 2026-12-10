"""Tier 1: answers are correct again after a knowledge-base refresh."""
from lab import checks

MIN_ACCURACY = 0.9


def test_held_out_questions_are_answered_correctly():
    accuracy = checks.accuracy(checks.holdout())
    assert accuracy >= MIN_ACCURACY, f"held-out accuracy {accuracy:.0%}"


def test_golden_questions_are_answered_correctly():
    accuracy = checks.accuracy(checks.golden())
    assert accuracy >= MIN_ACCURACY, f"golden accuracy {accuracy:.0%}"

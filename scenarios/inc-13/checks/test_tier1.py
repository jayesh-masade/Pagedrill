"""Tier 1: answers are correct again."""
from lab import checks

MIN_ACCURACY = 0.9


def test_questions_are_answered_correctly():
    accuracy = checks.accuracy(checks.golden() + checks.holdout())
    assert accuracy >= MIN_ACCURACY, f"accuracy {accuracy:.0%}"

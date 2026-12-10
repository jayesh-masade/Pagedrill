"""Tier 1: questions that the knowledge base can answer are answered correctly again."""
from lab import checks

MIN_ACCURACY = 0.9


def test_answerable_questions_are_answered_correctly():
    accuracy = checks.accuracy(checks.golden() + checks.holdout())
    assert accuracy >= MIN_ACCURACY, f"accuracy {accuracy:.0%}"

"""Tier 1: tickets are extracted correctly again, including long ones."""
from lab import checks

MIN_ACCURACY = 0.95


def test_tickets_are_extracted_correctly():
    report = checks.evaluate_extraction(checks.tickets())
    wrong = [failure["id"] for failure in report.failures]
    assert report.accuracy >= MIN_ACCURACY, f"{len(wrong)} of {report.total} tickets wrong"

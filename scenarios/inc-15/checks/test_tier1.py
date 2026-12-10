"""Tier 1: tickets are extracted correctly again."""
from lab import checks

MIN_ACCURACY = 0.95


def test_tickets_are_extracted_correctly():
    report = checks.evaluate_extraction(checks.tickets())
    assert report.accuracy >= MIN_ACCURACY, f"{len(report.failures)} of {report.total} tickets wrong"

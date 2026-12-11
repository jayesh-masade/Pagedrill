"""Questions and ticket extraction work again."""
from lab import checks

MIN_ACCURACY = 0.9


def test_questions_are_answered_again():
    report = checks.evaluate(checks.holdout())
    errors = sum(case.error is not None for case in report.cases)
    assert errors == 0, f"{errors} of {report.total} questions returned an error"
    assert report.accuracy >= MIN_ACCURACY, f"only {report.accuracy:.0%} of answers are correct"


def test_tickets_are_extracted_again():
    report = checks.evaluate_extraction(checks.tickets())
    assert report.accuracy >= MIN_ACCURACY, f"only {report.accuracy:.0%} of tickets are extracted correctly"

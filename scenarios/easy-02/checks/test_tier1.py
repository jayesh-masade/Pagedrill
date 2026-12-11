"""Uncached questions are fast again, and still answered correctly."""
import statistics

from lab import checks

MAX_MEDIAN_S = 0.2
MIN_ACCURACY = 0.9


def test_uncached_questions_are_fast_again():
    cases = checks.holdout()[:20]
    results = checks.load_test(checks.ask_requests(cases), concurrency=2)
    failed = sum(result.status != 200 for result in results)
    assert failed == 0, f"{failed} of {len(results)} requests failed"
    median = statistics.median(result.seconds for result in results)
    assert median <= MAX_MEDIAN_S, f"median latency of an uncached question is {median:.2f} s"


def test_answers_are_still_correct():
    accuracy = checks.accuracy(checks.holdout())
    assert accuracy >= MIN_ACCURACY, f"only {accuracy:.0%} of answers are correct"

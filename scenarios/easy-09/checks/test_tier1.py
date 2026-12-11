"""Ordinary and long questions are accepted and answered again."""
from lab import checks

MIN_ACCURACY = 0.9


def test_questions_are_answered_again():
    report = checks.evaluate(checks.holdout())
    errors = sum(case.error is not None for case in report.cases)
    assert errors == 0, f"{errors} of {report.total} questions returned an error"
    assert report.accuracy >= MIN_ACCURACY, f"only {report.accuracy:.0%} of answers are correct"


def test_a_long_question_is_accepted():
    question = "How long does the free trial last? " + "Please include every detail that matters. " * 35
    response = checks.ask(question[:1500])
    assert response.status_code == 200, f"a 1500-character question returned {response.status_code}"


def test_streaming_accepts_an_ordinary_question():
    question = "What happens to my data after I cancel my subscription plan?"
    stream = checks.stream_answer(checks.APP_URL, question)
    assert stream.status == 200 and stream.text.strip(), f"GET /ask/stream returned {stream.status}"

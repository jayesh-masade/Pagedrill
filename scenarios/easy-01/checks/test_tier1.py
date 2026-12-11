"""Questions are answered again, on both the plain and the streaming route."""
from lab import checks

MIN_ACCURACY = 0.9


def test_questions_are_answered_again():
    report = checks.evaluate(checks.holdout())
    errors = sum(case.error is not None for case in report.cases)
    assert errors == 0, f"{errors} of {report.total} questions returned an error"
    assert report.accuracy >= MIN_ACCURACY, f"only {report.accuracy:.0%} of answers are correct"


def test_a_question_gets_five_sources_by_default():
    response = checks.ask("How long does the free trial last?")
    assert response.status_code == 200, f"POST /ask returned {response.status_code}"
    assert len(response.json()["sources"]) == 5


def test_streaming_answers_work():
    stream = checks.stream_answer(checks.APP_URL, "How long does the free trial last?")
    assert stream.status == 200 and stream.text.strip(), "GET /ask/stream did not return an answer"

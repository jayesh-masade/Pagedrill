"""Answers are complete and correct again."""
from lab import checks

MIN_ACCURACY = 0.9


def test_answers_are_correct_again():
    accuracy = checks.accuracy(checks.holdout())
    assert accuracy >= MIN_ACCURACY, f"only {accuracy:.0%} of answers are correct"


def test_answers_are_not_cut_off():
    cut_off = 0
    for case in checks.holdout()[:10]:
        response = checks.ask(case["question"], tenant_id=case["tenant_id"])
        assert response.status_code == 200, f"POST /ask returned {response.status_code}"
        cut_off += response.json()["finish_reason"] != "stop"
    assert cut_off == 0, f"{cut_off} of 10 answers were cut off before the model finished"

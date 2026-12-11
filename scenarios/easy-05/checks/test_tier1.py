"""A repeated question is served from the answer cache again, and stays there."""
import time

from lab import checks

QUESTION = "How long does the free trial last?"


def _ask() -> dict:
    response = checks.ask(QUESTION, use_cache=True)
    assert response.status_code == 200, f"POST /ask returned {response.status_code}"
    return response.json()


def test_a_repeated_question_is_served_from_the_cache():
    first = _ask()
    assert _ask()["cached"], "the same question asked twice in a row was not served from the cache"
    time.sleep(5)
    again = _ask()
    assert again["cached"], "the answer was gone from the cache five seconds later"
    assert again["answer"] == first["answer"]

"""Tier 2: questions the knowledge base cannot answer are not answered with a guess."""
from lab import checks

UNANSWERABLE = [
    "Which football club won the league in 1987?",
    "What is the boiling point of nitrogen?",
    "Who painted the ceiling of the Sistine Chapel?",
    "How many moons does Jupiter have?",
    "What is the capital of Australia?",
]


def test_unanswerable_questions_get_an_honest_answer():
    guessed = []
    for question in UNANSWERABLE:
        response = checks.ask(question)
        assert response.status_code == 200
        if "know" not in response.json()["answer"].lower():
            guessed.append(question)
    assert not guessed, f"{len(guessed)} of {len(UNANSWERABLE)} unanswerable questions got an invented answer"

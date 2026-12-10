"""Tier 1: questions in the long-running support-desk conversations are answered again."""
from lab import checks


def test_long_conversations_are_answered():
    cases = checks.golden()[:5]
    requests = [
        {**request, "json": {**request["json"], "session_id": f"agent-desk-{desk:02d}"}}
        for desk, request in enumerate(checks.ask_requests(cases), start=1)
    ]
    results = checks.load_test(requests, concurrency=2)
    assert all(result.status == 200 for result in results), [result.status for result in results]
    wrong = [case["id"] for case, result in zip(cases, results) if case["answer"].lower() not in result.body["answer"].lower()]
    assert not wrong, f"{len(wrong)} answers in long conversations were wrong"

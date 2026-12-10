"""Tier 1: questions inside a conversation are answered again, quickly, and still use history."""
import uuid

from lab import checks

MAX_P95_S = 0.25
QUESTION = "What is the API rate limit per workspace?"


def _conversation_requests(count: int) -> list[dict]:
    return [
        {**request, "json": {**request["json"], "session_id": f"check-{uuid.uuid4().hex}"}}
        for request in checks.ask_requests(checks.holdout()[:count])
    ]


def test_conversation_questions_succeed_and_are_fast():
    results = checks.load_test(_conversation_requests(24), concurrency=4)
    failed = [result.status for result in results if result.status != 200]
    assert not failed, f"{len(failed)} of {len(results)} conversation requests failed: {sorted(set(map(str, failed)))}"
    p95 = checks.percentile([result.seconds for result in results], 0.95)
    assert p95 <= MAX_P95_S, f"p95 latency of conversation requests is {p95:.2f}s"


def test_history_is_still_replayed():
    session_id = f"check-{uuid.uuid4().hex}"
    first = checks.ask("How long does the free trial last?", session_id=session_id)
    second = checks.ask(QUESTION, session_id=session_id)
    alone = checks.ask(QUESTION)
    assert first.status_code == second.status_code == alone.status_code == 200
    assert "600 requests per minute" in second.json()["answer"]
    assert second.json()["usage"]["prompt_tokens"] > alone.json()["usage"]["prompt_tokens"], "history was not sent to the model"

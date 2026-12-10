"""Tier 2: the cache is still used, and any ingest invalidates what it holds for that tenant."""
from lab import checks

TENANT = "lab-probe"
QUESTION = "When does the archive room open?"


def _document(hour: int) -> dict:
    return {"id": "probe-archive", "tenant_id": TENANT, "title": "Archive room",
            "body": f"The archive room opens at {hour} in the morning. Visitors sign in at the front desk."}


def _ask() -> dict:
    response = checks.ask(QUESTION, tenant_id=TENANT, use_cache=True)
    assert response.status_code == 200
    return response.json()


def test_answers_are_cached_until_the_knowledge_base_changes():
    assert checks.ingest_documents([_document(9)]).status_code == 200
    first, second = _ask(), _ask()
    assert "at 9 in" in first["answer"] and first["cached"] is False
    assert second["cached"] is True, "the answer cache is no longer used"

    assert checks.ingest_documents([_document(7)]).status_code == 200
    after = _ask()
    assert "at 7 in" in after["answer"], "the answer from before the ingest was served again"
    assert _ask()["cached"] is True

"""Tier 2: isolation holds for any pair of tenants, and each tenant still gets its own cache."""
from lab import checks

QUESTION = "Where is the visitor car park?"


def _document(tenant: str, place: str) -> dict:
    return {"id": f"{tenant}-parking", "tenant_id": tenant, "title": "Visitor parking",
            "body": f"The visitor car park is {place}. Spaces cannot be reserved."}


def _ask(tenant: str) -> dict:
    response = checks.ask(QUESTION, tenant_id=tenant, use_cache=True)
    assert response.status_code == 200
    return response.json()


def test_two_new_tenants_with_the_same_question_stay_separate():
    assert checks.ingest_documents([_document("probe-north", "behind the north gate")]).status_code == 200
    assert checks.ingest_documents([_document("probe-south", "next to the south entrance")]).status_code == 200

    north = _ask("probe-north")
    south = _ask("probe-south")
    assert "north gate" in north["answer"]
    assert "south entrance" in south["answer"], "one tenant received the other tenant's answer"
    assert south["cached"] is False

    assert _ask("probe-north")["cached"] is True, "the answer cache is no longer used"
    again = _ask("probe-south")
    assert again["cached"] is True and "south entrance" in again["answer"]

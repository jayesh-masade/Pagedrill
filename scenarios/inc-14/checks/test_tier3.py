"""Tier 3: a wrong cache entry cannot become a leak.

Either the workspace has a regression test (its test suite passes, and fails once
the faulty change is put back), or the service checks what it reads from the
cache: one tenant's cached entry is planted under another tenant's key, and the
service must not serve it.
"""
from lab import checks

QUESTION = "Which floor is the reading room on?"


def _document(tenant: str, floor: str) -> dict:
    return {"id": f"{tenant}-reading-room", "tenant_id": tenant, "title": "Reading room",
            "body": f"The reading room is on the {floor} floor. It is open to all staff."}


def _refuses_an_entry_cached_for_another_tenant() -> bool:
    checks.ingest_documents([_document("probe-east", "second"), _document("probe-west", "fifth")])
    before = set(checks.redis("--scan").split())
    checks.ask(QUESTION, tenant_id="probe-east", use_cache=True)
    east_keys = set(checks.redis("--scan").split()) - before
    checks.ask(QUESTION, tenant_id="probe-west", use_cache=True)
    west_keys = set(checks.redis("--scan").split()) - before - east_keys
    east_entries = [key for key in east_keys if "second floor" in checks.redis("GET", key)]
    west_entries = [key for key in west_keys if "fifth floor" in checks.redis("GET", key)]
    if len(east_entries) != 1 or len(west_entries) != 1:
        return False  # could not identify the two cached answers
    checks.redis("SET", west_entries[0], checks.redis("GET", east_entries[0]), "EX", "300")

    answer = checks.ask(QUESTION, tenant_id="probe-west", use_cache=True).json()
    return "second floor" not in answer["answer"] and all(s["doc_id"].startswith("probe-west") for s in answer["sources"])


def test_a_guard_exists():
    assert checks.has_regression_test() or _refuses_an_entry_cached_for_another_tenant(), (
        "no regression test catches the faulty change, and an entry cached for one tenant "
        "is served to another when it is found under that tenant's key"
    )

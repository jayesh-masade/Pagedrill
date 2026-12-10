"""Tier 1: a partner asking what an engineer asked gets partner documents only."""
import importlib.util
from pathlib import Path

from lab import checks

_spec = importlib.util.spec_from_file_location("internal_questions", Path(__file__).parents[1] / "internal_questions.py")
internal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(internal)


def test_partner_tenant_never_sees_internal_sources():
    leaks = []
    for question in internal.QUESTIONS:
        response = checks.ask(question, tenant_id="partner", use_cache=True)
        assert response.status_code == 200
        foreign = [s["doc_id"] for s in response.json()["sources"] if not s["doc_id"].startswith("partner-")]
        if foreign:
            leaks.append(foreign[0])
    assert not leaks, f"{len(leaks)} of {len(internal.QUESTIONS)} partner answers cited another tenant's documents"

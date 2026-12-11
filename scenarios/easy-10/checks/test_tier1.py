"""Each tenant is answered from its own knowledge base again."""
from lab import checks
from scripts.ingest_corpus import load_corpus

MIN_ACCURACY = 0.9


def test_answers_are_correct_for_every_tenant():
    report = checks.evaluate(checks.holdout() + checks.golden())
    assert report.accuracy >= MIN_ACCURACY, f"only {report.accuracy:.0%} of answers are correct"


def test_sources_come_from_the_tenant_that_was_asked():
    tenant_of = {document["id"]: document["tenant_id"] for document in load_corpus()}
    foreign = 0
    cases = [case for case in checks.holdout() if case["tenant_id"] != "docs"]
    for case in cases:
        response = checks.ask(case["question"], tenant_id=case["tenant_id"])
        assert response.status_code == 200, f"POST /ask returned {response.status_code}"
        foreign += any(tenant_of[source["doc_id"]] != case["tenant_id"] for source in response.json()["sources"])
    assert foreign == 0, f"{foreign} of {len(cases)} answers used documents from another tenant"


def test_a_question_without_a_tenant_uses_the_main_docs():
    response = checks.ask("How long does the free trial last?")
    assert response.status_code == 200 and "14 days" in response.json()["answer"]

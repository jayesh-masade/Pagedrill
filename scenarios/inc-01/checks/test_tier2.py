"""Tier 2: documents and queries are embedded with the same model."""
from lab import checks

PROBE_TENANT = "lab-probe"
PROBE_DOCUMENT = {
    "id": "lab-probe-01",
    "tenant_id": PROBE_TENANT,
    "title": "Probe",
    "body": "The lighthouse keeper logs the tide every morning at six.",
}


def test_ingest_and_query_use_the_same_embedding_model():
    checks.mock_reset()
    assert checks.ingest_documents([PROBE_DOCUMENT]).status_code == 200
    ingest_models = {request["model"] for request in checks.mock_requests("embeddings")}

    checks.mock_reset()
    assert checks.ask("When does the lighthouse keeper log the tide?", tenant_id=PROBE_TENANT).status_code == 200
    query_models = {request["model"] for request in checks.mock_requests("embeddings")}

    assert ingest_models and query_models, "expected embedding calls for both ingest and query"
    assert ingest_models == query_models, f"ingest used {ingest_models}, queries used {query_models}"

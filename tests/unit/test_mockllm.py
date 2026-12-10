"""The mock model API, exercised in-process (no containers, no embedding models)."""
import json

import pytest
from fastapi.testclient import TestClient

from mockllm import answering, tokens
from mockllm.faults import state
from mockllm.main import app

PROMPT = """Context:
[1] Free trial (billing-06)
Every new workspace starts with a free trial that lasts 14 days. No credit card is required.

[2] Refund policy (billing-09)
Annual subscriptions can be refunded in full within 10 days of purchase.

Question: {question}"""

TICKET = '''Ticket:
"""
From: dana@northwind.example
Subject: Sync jobs failing
Workspace: nw-prod
Plan: Scale
Reference: TKT-12345

Our connector is failing with HAL-2003. Please re-create the replication slot.
"""'''


@pytest.fixture
def client():
    state.reset()
    with TestClient(app) as test_client:
        yield test_client
    state.reset()


def chat(client, content, **extra):
    payload = {"model": "chat-small-1", "messages": [{"role": "user", "content": content}], **extra}
    return client.post("/v1/chat/completions", json=payload)


def test_answer_is_extracted_from_the_matching_context_passage(client):
    body = chat(client, PROMPT.format(question="How long does the free trial last?")).json()
    message = body["choices"][0]["message"]["content"]
    assert message == "Every new workspace starts with a free trial that lasts 14 days. [1]"
    assert body["choices"][0]["finish_reason"] == "stop"


def test_answer_depends_on_the_context(client):
    question = "How long does the free trial last?"
    without_passage = "Context:\n[1] Refund policy (billing-09)\nAnnual subscriptions can be refunded.\n\n"
    body = chat(client, f"{without_passage}Question: {question}").json()
    assert body["choices"][0]["message"]["content"] == answering.DONT_KNOW


def test_earlier_passage_wins_a_tie(client):
    prompt = "Context:\n[1] A\nThe limit is 5 pipelines.\n\n[2] B\nThe limit is 9 pipelines.\n\nQuestion: What is the pipelines limit?"
    assert chat(client, prompt).json()["choices"][0]["message"]["content"].endswith("5 pipelines. [1]")


def test_completions_are_deterministic(client):
    prompt = PROMPT.format(question="Within how many days can annual subscriptions be refunded?")
    first, second = chat(client, prompt).json(), chat(client, prompt).json()
    assert first["choices"] == second["choices"]
    assert first["usage"] == second["usage"]
    assert first["id"] == second["id"]


def test_usage_counts_prompt_and_completion_tokens(client):
    prompt = PROMPT.format(question="How long does the free trial last?")
    body = chat(client, prompt).json()
    usage = body["usage"]
    assert usage["prompt_tokens"] == tokens.count(prompt) + 4
    assert usage["completion_tokens"] == tokens.count(body["choices"][0]["message"]["content"])
    assert usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"]


def test_max_tokens_truncates_and_reports_length(client):
    body = chat(client, PROMPT.format(question="How long does the free trial last?"), max_tokens=5).json()
    assert body["choices"][0]["finish_reason"] == "length"
    assert body["usage"]["completion_tokens"] == 5
    assert body["choices"][0]["message"]["content"] == "Every new workspace starts with"


def test_json_mode_returns_ticket_fields(client):
    body = chat(client, TICKET, response_format={"type": "json_object"}).json()
    fields = json.loads(body["choices"][0]["message"]["content"])
    assert fields["ticket_id"] == "TKT-12345"
    assert fields["customer_email"] == "dana@northwind.example"
    assert fields["plan"] == "Scale"
    assert fields["error_codes"] == ["HAL-2003"]
    assert fields["requested_actions"] == ["Please re-create the replication slot."]
    assert fields["severity"] == "high"


def test_truncated_json_is_not_parseable(client):
    body = chat(client, TICKET, response_format={"type": "json_object"}, max_tokens=30).json()
    assert body["choices"][0]["finish_reason"] == "length"
    with pytest.raises(json.JSONDecodeError):
        json.loads(body["choices"][0]["message"]["content"])


def test_streaming_reassembles_to_the_same_answer(client):
    prompt = PROMPT.format(question="How long does the free trial last?")
    expected = chat(client, prompt).json()
    with client.stream(
        "POST",
        "/v1/chat/completions",
        json={"model": "chat-small-1", "messages": [{"role": "user", "content": prompt}], "stream": True},
    ) as response:
        lines = [line for line in response.iter_lines() if line.startswith("data: ")]
    assert lines[-1] == "data: [DONE]"
    chunks = [json.loads(line[len("data: "):]) for line in lines[:-1]]
    text = "".join(chunk["choices"][0]["delta"].get("content", "") for chunk in chunks)
    assert text == expected["choices"][0]["message"]["content"]
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop"
    assert chunks[-1]["usage"] == expected["usage"]


def test_unknown_model_is_rejected(client):
    response = chat(client, "hello")
    assert response.status_code == 200
    response = client.post("/v1/chat/completions", json={"model": "nope", "messages": []})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "model_not_found"


def test_context_window_is_enforced(client):
    response = chat(client, "word " * 5000)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "context_length_exceeded"


def test_fail_next_returns_429_with_retry_after(client):
    client.post("/admin/faults", json={"fail_next": 2, "retry_after_s": 3})
    statuses = [chat(client, "hello") for _ in range(3)]
    assert [r.status_code for r in statuses] == [429, 429, 200]
    assert statuses[0].headers["retry-after"] == "3"
    assert statuses[0].json()["error"]["type"] == "rate_limit_error"
    assert client.get("/admin/stats").json() == {"chat.requests": 3, "chat.rate_limited": 2, "chat.ok": 1}


def test_rate_limit_window_rejects_requests_over_the_limit(client):
    client.post("/admin/faults", json={"rate_limit": {"limit": 2, "window_s": 60}})
    statuses = [chat(client, "hello") for _ in range(4)]
    assert [r.status_code for r in statuses] == [200, 200, 429, 429]
    assert 1 <= int(statuses[2].headers["retry-after"]) <= 60


def test_fault_scope_limits_which_endpoint_is_affected(client):
    client.post("/admin/faults", json={"scope": "embeddings", "fail_next": 5})
    assert chat(client, "hello").status_code == 200


def test_truncate_fault_caps_completion_length(client):
    client.post("/admin/faults", json={"truncate_tokens": 4})
    body = chat(client, PROMPT.format(question="How long does the free trial last?")).json()
    assert body["choices"][0]["finish_reason"] == "length"
    assert body["usage"]["completion_tokens"] == 4


def test_latency_fault_delays_the_response(client):
    import time

    client.post("/admin/faults", json={"latency_ms": 200})
    started = time.perf_counter()
    assert chat(client, "hello").status_code == 200
    assert time.perf_counter() - started >= 0.2


def test_reset_clears_faults_and_stats(client):
    client.post("/admin/faults", json={"fail_next": 5, "latency_ms": 50, "hang": True})
    client.post("/admin/reset")
    faults = client.get("/admin/faults").json()
    assert (faults["fail_next"], faults["latency_ms"], faults["hang"]) == (0, 0, False)
    assert client.get("/admin/stats").json() == {}


# --- behaviours added for later incidents ------------------------------------

SYSTEM_GROUNDED = "Answer using only the context. If the context does not contain the answer, say you don't know."
SYSTEM_UNGROUNDED = "You are a friendly assistant. Be concise."


def chat_with_system(client, system, user, **extra):
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    return client.post("/v1/chat/completions", json={"model": "chat-small-1", "messages": messages, **extra})


def test_model_admits_ignorance_only_when_told_to(client):
    prompt = PROMPT.format(question="Who painted the ceiling of the Sistine Chapel?")
    grounded = chat_with_system(client, SYSTEM_GROUNDED, prompt).json()["choices"][0]["message"]["content"]
    guess = chat_with_system(client, SYSTEM_UNGROUNDED, prompt).json()["choices"][0]["message"]["content"]
    assert grounded == answering.DONT_KNOW
    assert guess == answering.UNGROUNDED_GUESS
    # An answerable question is answered from the context either way.
    answerable = PROMPT.format(question="How long does the free trial last?")
    assert "14 days" in chat_with_system(client, SYSTEM_UNGROUNDED, answerable).json()["choices"][0]["message"]["content"]


def test_grounding_instruction_may_also_sit_in_the_user_message(client):
    prompt = "If the answer is not in the context, say you do not know.\n\n" + PROMPT.format(question="How many moons does Jupiter have?")
    content = chat_with_system(client, SYSTEM_UNGROUNDED, prompt).json()["choices"][0]["message"]["content"]
    assert content == answering.DONT_KNOW


def test_json_mode_uses_the_key_names_the_prompt_asks_for(client):
    system = "Extract the ticket. Keys: ticket_id, area, actions, priority, colour. Use null if unknown."
    body = chat_with_system(client, system, TICKET, response_format={"type": "json_object"}).json()
    fields = json.loads(body["choices"][0]["message"]["content"])
    assert list(fields) == ["ticket_id", "area", "actions", "priority", "colour"]
    assert fields["area"] == "connectors" and fields["priority"] == "high"
    assert fields["actions"] == ["Please re-create the replication slot."]
    assert fields["colour"] is None  # a key the model knows nothing about


def test_omit_json_keys_fault_leaves_fields_out(client):
    client.post("/admin/faults", json={"omit_json_keys": ["severity", "plan"]})
    body = chat(client, TICKET, response_format={"type": "json_object"}).json()
    fields = json.loads(body["choices"][0]["message"]["content"])
    assert "severity" not in fields and "plan" not in fields and fields["ticket_id"] == "TKT-12345"


def test_rerank_scores_documents_by_overlap_with_the_query(client):
    payload = {"model": "rerank-small-1", "query": "How long does the free trial last?",
               "documents": ["Refunds take 10 days.", "The free trial lasts 14 days.", "Nothing relevant."]}
    results = client.post("/v1/rerank", json=payload).json()["results"]
    assert [result["index"] for result in results] == [1, 0, 2]
    assert results[0]["relevance_score"] == 1.0 and results[2]["relevance_score"] == 0.0


def test_strict_rate_limit_counts_rejected_requests(client):
    client.post("/admin/faults", json={"rate_limit": {"limit": 2, "window_s": 60, "count_rejected": True}})
    assert [chat(client, "hello").status_code for _ in range(5)] == [200, 200, 429, 429, 429]


def test_request_log_records_kind_model_time_and_a_key_per_body(client):
    chat(client, "hello"), chat(client, "hello"), chat(client, "goodbye")
    log = client.get("/admin/requests").json()
    assert [entry["kind"] for entry in log] == ["chat"] * 3 and log[0]["model"] == "chat-small-1"
    assert log[0]["key"] == log[1]["key"] != log[2]["key"]
    assert log[0]["t"] <= log[1]["t"] <= log[2]["t"]

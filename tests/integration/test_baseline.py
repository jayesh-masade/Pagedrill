"""Milestone 1: the healthy baseline, end to end."""
import json
import math
import subprocess
from pathlib import Path

import httpx

from evals.run_eval import push_metrics, run_eval
from tests.integration.conftest import (
    APP_URL,
    GRAFANA_URL,
    JAEGER_URL,
    PROMETHEUS_URL,
    PUSHGATEWAY_URL,
    TOXIPROXY_URL,
    wait_for,
)

ROOT = Path(__file__).resolve().parents[2]
TRIAL_QUESTION = "How long does the free trial last?"


def ask(app, question: str, **extra) -> dict:
    response = app.post("/ask", json={"question": question, "use_cache": False, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b))


# --- service endpoints -------------------------------------------------------


def test_health_reports_dependencies(app):
    body = app.get("/health").json()
    assert body["status"] == "ok"
    assert body["checks"] == {"postgres": "ok", "redis": "ok"}


def test_ask_answers_from_the_retrieved_context(app):
    body = ask(app, TRIAL_QUESTION)
    assert "14 days" in body["answer"]
    assert body["sources"][0]["doc_id"] == "billing-06"
    assert len(body["sources"]) == 5
    assert body["sources"][0]["similarity"] > 0.7
    assert body["finish_reason"] == "stop"
    assert body["usage"]["prompt_tokens"] > 0 and body["usage"]["completion_tokens"] > 0
    assert len(body["trace_id"]) == 32


def test_ask_says_it_does_not_know_when_the_corpus_has_no_answer(app):
    assert "don't know" in ask(app, "Which football club won the league in 1987?")["answer"]


def test_ask_is_deterministic(app):
    first, second = ask(app, TRIAL_QUESTION), ask(app, TRIAL_QUESTION)
    assert first["answer"] == second["answer"]
    assert first["sources"] == second["sources"]
    assert first["usage"] == second["usage"]


def test_ask_is_scoped_to_the_tenant(app):
    question = "Within how many minutes must a page be acknowledged?"
    in_tenant = ask(app, question, tenant_id="sre")
    assert "within 5 minutes" in in_tenant["answer"]
    assert all(source["doc_id"].startswith("sre-") for source in in_tenant["sources"])
    other_tenant = ask(app, question, tenant_id="docs")
    assert not any(source["doc_id"].startswith("sre-") for source in other_tenant["sources"])


def test_small_tenants_still_get_top_k_sources(app):
    body = ask(app, "What resale margin do Premier partners receive?", tenant_id="partner")
    assert len(body["sources"]) == 5


def test_answer_cache_serves_repeat_questions(app):
    question = "How many concurrent backfills can a workspace run?"
    first = app.post("/ask", json={"question": question}).json()
    second = app.post("/ask", json={"question": question}).json()
    assert first["cached"] is False
    assert second["cached"] is True
    assert second["answer"] == first["answer"]


def test_session_history_is_stored_and_replayed(app):
    import uuid

    session_id = f"test-{uuid.uuid4().hex}"
    first = ask(app, TRIAL_QUESTION, session_id=session_id)
    second = ask(app, "What is the API rate limit per workspace?", session_id=session_id)
    assert "600 requests per minute" in second["answer"]
    # The second prompt carries the first turn, so it is longer than the same question without history.
    without_history = ask(app, "What is the API rate limit per workspace?")
    assert second["usage"]["prompt_tokens"] > without_history["usage"]["prompt_tokens"]
    assert "14 days" in first["answer"]


def test_stream_emits_sources_then_tokens_then_done(app):
    expected = ask(app, TRIAL_QUESTION)
    events = []
    with app.stream("GET", "/ask/stream", params={"question": TRIAL_QUESTION}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        event = None
        for line in response.iter_lines():
            if line.startswith("event: "):
                event = line[len("event: "):]
            elif line.startswith("data: "):
                events.append((event, json.loads(line[len("data: "):])))
    names = [name for name, _ in events]
    assert names[0] == "sources" and names[-1] == "done"
    assert set(names[1:-1]) == {"token"} and len(names) > 5
    assert "".join(data["text"] for name, data in events if name == "token") == expected["answer"]
    assert events[0][1]["sources"] == expected["sources"]
    assert events[-1][1] == {"finish_reason": "stop", "usage": expected["usage"]}


def test_extract_returns_the_expected_fields_for_every_sample_ticket(app):
    tickets = [json.loads(line) for line in (ROOT / "data" / "tickets.jsonl").read_text().splitlines()]
    for ticket in tickets:
        response = app.post("/extract", json={"text": ticket["text"]})
        assert response.status_code == 200, (ticket["id"], response.text)
        assert response.json() == ticket["expected"], ticket["id"]


def test_extract_fails_loudly_when_the_model_output_is_cut_off(app, mockllm):
    mockllm.post("/admin/faults", json={"scope": "chat", "truncate_tokens": 40}).raise_for_status()
    ticket = json.loads((ROOT / "data" / "tickets.jsonl").read_text().splitlines()[0])
    response = app.post("/extract", json={"text": ticket["text"]})
    assert response.status_code == 502
    assert "finish_reason=length" in response.json()["detail"]


# --- model gateway behaviour -------------------------------------------------


def test_embedding_models_share_a_dimension_but_not_a_vector_space(mockllm):
    texts = ["How long does the free trial last?", "Audit logs are retained for 400 days."]
    vectors = {}
    for model in ("embed-english-small-v1", "embed-english-small-v2"):
        response = mockllm.post("/v1/embeddings", json={"model": model, "input": texts})
        assert response.status_code == 200
        vectors[model] = [item["embedding"] for item in response.json()["data"]]
        assert {len(vector) for vector in vectors[model]} == {384}
    v1, v2 = vectors["embed-english-small-v1"], vectors["embed-english-small-v2"]
    # The same text embedded by the two models is no closer than unrelated text.
    assert all(abs(cosine(a, b)) < 0.2 for a, b in zip(v1, v2))


def test_app_retries_rate_limited_calls_and_succeeds(app, mockllm):
    mockllm.post("/admin/faults", json={"scope": "chat", "fail_next": 2, "retry_after_s": 0}).raise_for_status()
    body = ask(app, TRIAL_QUESTION)
    assert "14 days" in body["answer"]
    stats = mockllm.get("/admin/stats").json()
    assert stats["chat.requests"] == 3
    assert stats["chat.rate_limited"] == 2


def test_app_gives_up_after_bounded_attempts(app, mockllm):
    mockllm.post("/admin/faults", json={"scope": "chat", "fail_next": 50, "retry_after_s": 0}).raise_for_status()
    response = app.post("/ask", json={"question": TRIAL_QUESTION, "use_cache": False})
    assert response.status_code == 503
    assert mockllm.get("/admin/stats").json()["chat.requests"] == 4


# --- eval harness ------------------------------------------------------------


def test_golden_set_accuracy_is_high_and_published(stack):
    report = run_eval(APP_URL)
    failures = [(case.id, case.answer) for case in report.cases if not case.correct]
    assert report.total == 40
    assert report.accuracy >= 0.9, failures
    assert report.retrieval_hit_rate >= 0.9

    push_metrics(report, PUSHGATEWAY_URL)

    def scraped():
        result = httpx.get(f"{PROMETHEUS_URL}/api/v1/query", params={"query": "assist_eval_accuracy"}).json()
        values = [float(series["value"][1]) for series in result["data"]["result"]]
        return values == [report.accuracy]

    assert wait_for(scraped, timeout_s=20)


def test_eval_runs_are_reproducible(stack):
    first, second = run_eval(APP_URL), run_eval(APP_URL)
    assert [(c.id, c.answer, c.correct, c.retrieval_hit) for c in first.cases] == [
        (c.id, c.answer, c.correct, c.retrieval_hit) for c in second.cases
    ]


# --- observability -----------------------------------------------------------


def test_ask_trace_has_a_span_per_pipeline_stage(app):
    trace_id = ask(app, "How many pipelines can a Starter workspace have?")["trace_id"]

    def fetch():
        response = httpx.get(f"{JAEGER_URL}/api/traces/{trace_id}")
        if response.status_code != 200:
            return None
        spans = response.json()["data"][0]["spans"]
        return spans if len(spans) >= 6 else None

    spans = wait_for(fetch, timeout_s=20)
    assert spans, f"trace {trace_id} did not reach Jaeger"
    by_name = {span["operationName"]: {tag["key"]: tag["value"] for tag in span["tags"]} for span in spans}
    assert {"embed", "retrieve", "rerank", "llm.chat", "llm.attempt"} <= set(by_name)

    assert by_name["embed"]["embedding.model"] == "embed-english-small-v1"
    assert by_name["retrieve"]["retrieval.top_k"] == 20
    assert by_name["retrieve"]["retrieval.returned"] == 20
    assert len(json.loads(by_name["retrieve"]["retrieval.similarity_scores"])) == 20
    assert by_name["rerank"]["rerank.top_k"] == 5
    assert by_name["llm.chat"]["llm.model"] == "chat-small-1"
    assert by_name["llm.chat"]["llm.finish_reason"] == "stop"
    assert by_name["llm.chat"]["llm.usage.prompt_tokens"] > 0
    assert by_name["llm.chat"]["llm.usage.completion_tokens"] > 0
    assert by_name["llm.attempt"]["llm.retry.attempt"] == 1


def test_prometheus_scrapes_the_app(app):
    ask(app, TRIAL_QUESTION)

    def targets_up():
        targets = httpx.get(f"{PROMETHEUS_URL}/api/v1/targets").json()["data"]["activeTargets"]
        health = {target["labels"]["job"]: target["health"] for target in targets}
        return health == {"assist-api": "up", "pushgateway": "up"}

    assert wait_for(targets_up, timeout_s=20)

    def has_series(metric: str) -> bool:
        result = httpx.get(f"{PROMETHEUS_URL}/api/v1/query", params={"query": metric}).json()
        return bool(result["data"]["result"])

    for metric in (
        'assist_requests_total{route="/ask"}',
        'assist_request_duration_seconds_bucket{route="/ask"}',
        'assist_llm_attempts_total{kind="chat",outcome="ok"}',
        'assist_llm_attempts_per_call_count{kind="chat"}',
        'assist_llm_tokens_sum{type="prompt"}',
        'assist_cache_requests_total{cache="embedding"}',
    ):
        assert wait_for(lambda: has_series(metric), timeout_s=20), metric


def test_grafana_dashboard_is_provisioned_and_its_queries_run(stack):
    dashboard = httpx.get(f"{GRAFANA_URL}/api/dashboards/uid/oncall").json()["dashboard"]
    assert [panel["title"] for panel in dashboard["panels"]] == [
        "Request latency (p50 / p95)",
        "Error rate and upstream 429 rate",
        "Model API attempts per call",
        "Tokens per chat completion",
        "Cache hit rate",
        "Eval accuracy",
    ]
    health = httpx.get(f"{GRAFANA_URL}/api/datasources/uid/prometheus/health").json()
    assert health["status"] == "OK", health
    for panel in dashboard["panels"]:
        for target in panel["targets"]:
            result = httpx.get(f"{PROMETHEUS_URL}/api/v1/query", params={"query": target["expr"]}).json()
            assert result["status"] == "success", (panel["title"], result)


def test_toxiproxy_fronts_every_dependency(stack):
    proxies = httpx.get(f"{TOXIPROXY_URL}/proxies").json()
    assert {name: proxy["enabled"] for name, proxy in proxies.items()} == {
        "mockllm": True,
        "postgres": True,
        "redis": True,
    }
    assert all(proxy["toxics"] == [] for proxy in proxies.values())


def test_app_logs_are_structured_json(app):
    ask(app, TRIAL_QUESTION)
    output = subprocess.run(
        ["docker", "compose", "logs", "app", "--no-log-prefix", "--tail", "30"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    entries = [json.loads(line) for line in output.splitlines() if line.strip()]
    assert entries
    assert all({"ts", "level", "logger", "event"} <= set(entry) for entry in entries)
    request = next(entry for entry in reversed(entries) if entry["event"] == "request")
    assert {"request_id", "trace_id", "route", "status", "duration_ms"} <= set(request)


# --- edge proxy --------------------------------------------------------------


def test_stream_reaches_clients_token_by_token_through_the_edge_proxy(app, mockllm):
    from lab import checks

    mockllm.post("/admin/faults", json={"stream_chunk_delay_ms": 60}).raise_for_status()
    timing = checks.stream_answer(checks.EDGE_URL, TRIAL_QUESTION)
    assert timing.status == 200 and "14 days" in timing.text
    assert timing.headers.get("content-encoding") == "gzip"  # the edge compresses
    assert timing.first_token_s < 0.6
    assert timing.arrival_times[-1] - timing.arrival_times[0] > 0.4  # and still does not hold tokens back


def test_edge_proxy_serves_the_same_api(stack):
    direct = httpx.get(f"{APP_URL}/health").json()
    through_edge = httpx.get("http://localhost:8080/health").json()
    assert through_edge == direct

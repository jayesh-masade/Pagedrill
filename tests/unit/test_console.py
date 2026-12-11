"""The web console's API, with the engine's long operations replaced by fakes."""
import threading
import time

import pytest
from fastapi.testclient import TestClient

from console import server
from lab import engine
from lab.scenario import list_ids, load

HEADERS = {"X-Lab-Console": "1"}
SCENARIO_ID = "inc-01"  # a full three-tier incident


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(engine, "STATE_DIR", tmp_path)
    monkeypatch.setattr(engine, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(engine, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(server, "_job", None)
    with TestClient(server.app) as test_client:
        yield test_client


@pytest.fixture
def session(client):
    state = {"scenario": SCENARIO_ID, "started_at": time.time(), "deadline": time.time() + 480,
             "hints_used": 0, "solution_viewed": False}
    engine.write_state(state)
    return state


def wait_for_job(client) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        job = client.get("/api/state").json()["job"]
        if job["status"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_page_is_served_and_self_contained(client):
    response = client.get("/")
    assert response.status_code == 200 and "On-call console" in response.text
    # Offline requirement: no scripts, styles or fonts from other hosts.
    assert "https://" not in response.text and "//cdn" not in response.text


def test_idle_state_lists_every_scenario(client):
    state = client.get("/api/state").json()
    assert state["active"] is None and state["job"] is None
    assert [s["id"] for s in state["scenarios"]] == list_ids()
    assert all(s["best_score"] is None and s["attempts"] == 0 for s in state["scenarios"])
    assert set(state["links"]) == {"Grafana", "Jaeger", "Prometheus", "Service API"}


def test_active_state_shows_the_page_but_no_answers(client, session):
    scenario = load(SCENARIO_ID)
    response = client.get("/api/state")
    active = response.json()["active"]
    assert active["title"] == scenario.title and active["alert"] == scenario.alert
    assert active["deadline"] == session["deadline"] and active["timebox_minutes"] == scenario.timebox_minutes
    assert [tier["weight"] for tier in active["tiers"]] == [tier.weight for tier in scenario.tiers]
    assert active["hints"] == [] and active["hints_total"] == 3 and active["last_attempt"] is None
    # Nothing unrevealed may travel to the browser.
    assert scenario.hints[0][:40] not in response.text
    assert scenario.postmortem[:40] not in response.text


def test_actions_need_the_console_header(client, session):
    for path in ("/api/hint", "/api/ship", "/api/solve", "/api/reset", "/api/load", "/api/start"):
        assert client.post(path, json={}).status_code == 403, path
    assert engine.read_state()["hints_used"] == 0


def test_hints_are_revealed_one_at_a_time(client, session):
    scenario = load(SCENARIO_ID)
    first = client.post("/api/hint", headers=HEADERS).json()
    assert (first["number"], first["total"], first["text"]) == (1, 3, scenario.hints[0])
    response = client.get("/api/state")
    assert response.json()["active"]["hints"] == [scenario.hints[0]]
    assert scenario.hints[1][:40] not in response.text
    for _ in range(2):
        client.post("/api/hint", headers=HEADERS)
    exhausted = client.post("/api/hint", headers=HEADERS)
    assert exhausted.status_code == 400 and "All 3 hints" in exhausted.text


def test_solve_returns_the_fix_and_is_recorded(client, session):
    solution = client.post("/api/solve", headers=HEADERS).json()
    assert solution["patch"] == load(SCENARIO_ID).solve_patch.read_text()
    assert solution["postmortem"].startswith("# Postmortem")
    assert client.get("/api/state").json()["active"]["solution_viewed"] is True


def test_actions_without_an_incident_are_clear_errors(client):
    for path in ("/api/ship", "/api/hint", "/api/solve"):
        response = client.post(path, headers=HEADERS)
        assert response.status_code == 400 and "No incident is active" in response.text
    assert client.post("/api/start", headers=HEADERS, json={"id": "inc-99"}).status_code == 400


def _fake_ship(scenario, score=50):
    def ship():
        with engine.step("Deploying workspace/ to a fresh environment"):
            pass
        with engine.step("Running checks"):
            pass
        tiers = [{"id": t.id, "name": t.name, "weight": t.weight, "passed": passed}
                 for t, passed in zip(scenario.tiers, (True, False, None))]
        attempt = {"attempt": 1, "at": "2026-12-10T12:00:00+00:00", "score": score, "elapsed_s": 301.5, "over_time": False,
                   "hints_used": 1, "solution_viewed": False, "service_healthy": True,
                   "diff": {"files": 2, "added": 9, "removed": 3}, "tiers": tiers, "patch_file": "x.patch"}
        return scenario, [], attempt, {"best": attempt, "attempts": [attempt]}
    return ship


def test_ship_runs_in_the_background_and_reports_steps_and_tiers(client, session, monkeypatch):
    scenario = load(SCENARIO_ID)
    monkeypatch.setattr(engine, "ship", _fake_ship(scenario))
    assert client.post("/api/ship", headers=HEADERS).json() == {"shipping": True}
    job = wait_for_job(client)
    assert job["kind"] == "ship" and job["status"] == "done" and job["error"] is None
    assert [(s["message"], s["status"]) for s in job["steps"]] == [
        ("Deploying workspace/ to a fresh environment", "done"), ("Running checks", "done")]
    result = job["result"]
    assert result["attempt"]["score"] == 50 and result["max_score"] == 100 and result["attempts"] == 1
    assert [t["passed"] for t in result["attempt"]["tiers"]] == [True, False, None]
    assert "patch_file" not in result["attempt"]


def test_only_one_long_operation_runs_at_a_time(client, session, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(engine, "reset", lambda teardown: release.wait(5))
    assert client.post("/api/reset", headers=HEADERS).status_code == 200
    for path in ("/api/ship", "/api/reset", "/api/load", "/api/hint", "/api/solve"):
        response = client.post(path, headers=HEADERS, json={})
        assert response.status_code == 409 and "still running" in response.text, path
    release.set()
    assert wait_for_job(client)["status"] == "done"


def test_a_failed_operation_shows_its_error_and_the_console_keeps_working(client, session, monkeypatch):
    def failing_ship():
        with engine.step("Deploying workspace/ to a fresh environment"):
            raise engine.LabError("The stack is not running.")

    monkeypatch.setattr(engine, "ship", failing_ship)
    client.post("/api/ship", headers=HEADERS)
    job = wait_for_job(client)
    assert job["status"] == "failed" and job["error"] == "The stack is not running."
    assert job["steps"][-1]["status"] == "failed"
    assert client.post("/api/hint", headers=HEADERS).status_code == 200


def test_last_attempt_only_shows_attempts_from_this_incident(client, session, monkeypatch):
    scenario = load(SCENARIO_ID)
    old = {"score": 100, "elapsed_s": 100, "at": "2020-01-01T00:00:00+00:00", "tiers": [], "diff": {}}
    engine._record_attempt(scenario, old, "")
    active = client.get("/api/state").json()
    assert active["active"]["last_attempt"] is None
    row = next(s for s in active["scenarios"] if s["id"] == SCENARIO_ID)
    assert row["best_score"] == 100  # but it still counts as the best score


def test_starter_incident_shows_its_guide(client):
    engine.write_state({"scenario": "easy-01", "started_at": time.time(), "deadline": None,
                        "hints_used": 0, "solution_viewed": False})
    active = client.get("/api/state").json()["active"]
    assert active["guide"] == load("easy-01").guide and "lab errors" in active["guide"]
    assert [tier["weight"] for tier in active["tiers"]] == [100]


def test_docker_timestamps_are_split_from_log_lines():
    raw = '2026-12-10T17:13:55.969123456Z {"event": "request", "status": 200}\n'
    assert server.split_docker_timestamp(raw) == ("2026-12-10T17:13:55.969123456Z", '{"event": "request", "status": 200}')
    assert server.split_docker_timestamp("2026-12-10T17:13:55.969123456Z \n") == ("2026-12-10T17:13:55.969123456Z", "")

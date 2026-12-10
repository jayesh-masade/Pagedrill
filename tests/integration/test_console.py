"""Milestone 4: the web console, run as a real process against the running stack."""
import json
import os
import subprocess
import time

import httpx
import pytest

from lab import engine, stack
from lab.paths import ROOT
from tests.integration.conftest import wait_for

PORT = 8911
URL = f"http://localhost:{PORT}"


@pytest.fixture
def console(stack_up, tmp_path):
    process = subprocess.Popen(
        [str(ROOT / "bin" / "lab"), "console", "--port", str(PORT)],
        env={**os.environ, "LAB_REPORTS_DIR": str(tmp_path / "reports")},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(base_url=URL, headers={"X-Lab-Console": "1"}, timeout=30) as client:
            assert wait_for(lambda: _reachable(client), timeout_s=20), "console did not start"
            yield client
    finally:
        process.terminate()
        process.wait(timeout=10)
        engine.reset(teardown=False)


def _reachable(client: httpx.Client) -> bool:
    try:
        return client.get("/api/state").status_code == 200
    except httpx.HTTPError:
        return False


def _finish_job(client: httpx.Client, timeout_s: float = 180) -> dict:
    def finished():
        job = client.get("/api/state").json()["job"]
        return job if job and job["status"] != "running" else None

    job = wait_for(finished, timeout_s=timeout_s, interval_s=1)
    assert job, "operation did not finish"
    assert job["status"] == "done", job["error"]
    return job


def _log_lines(client: httpx.Client, limit: int = 400) -> list[dict]:
    """Structured lines from the head of the log stream."""
    entries = []
    with client.stream("GET", "/api/logs/stream", params={"service": "app"}) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            text = json.loads(line[len("data: "):])
            if text.startswith("{"):
                entries.append(json.loads(text))
            if len(entries) >= limit or any(e.get("finish_reason") == "length" for e in entries):
                break
    return entries


def test_incident_from_page_to_ship_in_the_console(console):
    assert "On-call console" in console.get("/").text
    assert console.get("/api/state").json()["active"] is None

    # Start: the page, the countdown and progress steps
    console.post("/api/start", json={"id": "inc-05", "timer": True}).raise_for_status()
    job = _finish_job(console)
    assert [step["status"] for step in job["steps"]] == ["done"] * 5
    state = console.get("/api/state").json()
    active = state["active"]
    assert active["id"] == "inc-05" and "[FIRING]" in active["alert"]
    assert active["deadline"] - active["started_at"] == pytest.approx(8 * 60, abs=1)
    assert 0 < active["deadline"] - state["now"] <= 8 * 60

    # Log tail: live structured lines from the service, including the incident's signal
    entries = _log_lines(console)
    assert any(entry.get("finish_reason") == "length" for entry in entries)
    assert all({"ts", "level", "event"} <= set(entry) for entry in entries)

    # Hint
    assert console.post("/api/hint").json()["number"] == 1
    assert len(console.get("/api/state").json()["active"]["hints"]) == 1

    # Ship without a fix: tier results come back and are kept as the last attempt
    console.post("/api/ship").raise_for_status()
    result = _finish_job(console)["result"]
    assert result["attempt"]["score"] == 0 and result["max_score"] == 100
    assert [tier["passed"] for tier in result["attempt"]["tiers"]] == [False, None, None]
    last = console.get("/api/state").json()["active"]["last_attempt"]
    assert last["score"] == 0 and last["hints_used"] == 1 and last["diff"]["files"] == 0
    assert "tier1" in console.get("/api/ship/details").text

    # Traffic
    console.post("/api/load", json={"seconds": 2}).raise_for_status()
    rows = {row["route"]: row for row in _finish_job(console)["result"]["rows"]}
    assert {"/ask", "/health"} <= set(rows) and rows["/health"]["ok"] == rows["/health"]["requests"]

    # End incident: back to the healthy baseline
    console.post("/api/reset").raise_for_status()
    _finish_job(console)
    assert console.get("/api/state").json()["active"] is None
    assert httpx.get(f"{stack.APP_URL}/health").json()["version"] == "1.4.2"

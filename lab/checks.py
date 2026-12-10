"""Helpers for the hidden check files in scenarios/<id>/checks/.

Checks treat the running service as a black box: they drive it through its HTTP
API and documented ASSIST_* settings, and observe it through the mock model API,
toxiproxy and Postgres. They use their own thresholds and held-out data, so
editing the visible golden set or hard-coding its answers does not help.

The one place checks look inside workspace/ is `has_regression_test()`, which
runs the workspace's own test suite.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

from evals.run_eval import EvalReport, ExtractReport, load_golden, load_tickets, run_eval, run_extract_eval
from lab import stack, workspace
from lab.paths import SCENARIOS, WORKSPACE
from lab.scenario import Scenario
from lab.scenario import load as load_scenario
from scripts.ingest_corpus import ingest, load_corpus

APP_URL = stack.APP_URL
EDGE_URL = stack.EDGE_URL
EMBEDDING_MODELS = ("embed-english-small-v1", "embed-english-small-v2")
SHARED = SCENARIOS / "_shared"


def scenario() -> Scenario:
    """The scenario whose checks are running."""
    return load_scenario(os.environ["LAB_SCENARIO"])


# --- question answering ------------------------------------------------------


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def golden() -> list[dict]:
    return load_golden()


def holdout() -> list[dict]:
    """Questions the player never sees, over the same corpus as the golden set."""
    return _jsonl(SHARED / "holdout.jsonl")


def evaluate(cases: list[dict]) -> EvalReport:
    return run_eval(APP_URL, cases)


def accuracy(cases: list[dict]) -> float:
    """Share of questions answered correctly. Returns a bare number so that a failing
    assertion does not print the questions."""
    return evaluate(cases).accuracy


def served_accuracy(report: EvalReport) -> float | None:
    """Accuracy over the questions the service actually answered; None if it answered none."""
    served = [case for case in report.cases if case.error is None]
    return sum(case.correct for case in served) / len(served) if served else None


def refresh_corpus() -> None:
    """Re-ingest the whole corpus through the service, as a knowledge-base refresh does."""
    ingest(APP_URL, load_corpus())


def ingest_documents(documents: list[dict]) -> httpx.Response:
    return httpx.post(f"{APP_URL}/ingest", json={"documents": documents}, timeout=120)


def ask(question: str, **fields) -> httpx.Response:
    payload = {"question": question, "use_cache": False, **fields}
    return httpx.post(f"{APP_URL}/ask", json=payload, timeout=60)


# --- ticket extraction -------------------------------------------------------


def tickets() -> list[dict]:
    """Visible sample tickets plus held-out ones."""
    return load_tickets() + _jsonl(SHARED / "holdout_tickets.jsonl")


def evaluate_extraction(cases: list[dict]) -> ExtractReport:
    return run_extract_eval(APP_URL, cases)


# --- load --------------------------------------------------------------------


@dataclass
class Result:
    status: int | None  # None: no response (timeout or connection error)
    seconds: float
    body: dict | None = None


def _request(client: httpx.Client, request: dict) -> Result:
    started = time.perf_counter()
    try:
        response = client.request(**request)
    except httpx.HTTPError:
        return Result(None, time.perf_counter() - started)
    try:
        body = response.json()
    except ValueError:
        body = None
    return Result(response.status_code, time.perf_counter() - started, body)


def load_test(requests: list[dict], concurrency: int, timeout_s: float = 30) -> list[Result]:
    """Send requests (httpx keyword dicts: method, url, json, params) with a fixed number of
    concurrent clients, each sending its next request as soon as the previous one returns."""
    limits = httpx.Limits(max_connections=concurrency + 4)
    with httpx.Client(base_url=APP_URL, timeout=timeout_s, limits=limits) as client:
        with ThreadPoolExecutor(concurrency) as pool:
            return list(pool.map(lambda request: _request(client, request), requests))


def ask_requests(cases: list[dict], **fields) -> list[dict]:
    """Uncached /ask requests for a list of golden-style cases."""
    return [
        {"method": "POST", "url": "/ask",
         "json": {"question": c["question"], "tenant_id": c["tenant_id"], "use_cache": False, **fields}}
        for c in cases
    ]


def health_latencies_during(work: Callable[[], object], interval_s: float = 0.1) -> list[float]:
    """Probe /health repeatedly while `work` runs. A probe that fails or times out counts as 5 s."""
    latencies: list[float] = []
    stop = threading.Event()

    def probe() -> None:
        with httpx.Client(base_url=APP_URL, timeout=5) as client:
            while not stop.is_set():
                result = _request(client, {"method": "GET", "url": "/health"})
                latencies.append(result.seconds if result.status == 200 else 5.0)
                stop.wait(interval_s)

    thread = threading.Thread(target=probe, daemon=True)
    thread.start()
    try:
        work()
    finally:
        stop.set()
        thread.join()
    return latencies


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


# --- deployment --------------------------------------------------------------


def restart_app(env: dict[str, str] | None = None) -> bool:
    """Restart the service on the workspace code, optionally with extra settings. Returns health."""
    return stack.start_app("workspace", env)


def fresh_environment(env: dict[str, str] | None = None) -> bool:
    """Empty database and cache, then start the service on the workspace code. Returns health."""
    stack.stop_app()
    stack.reset_data()
    return stack.start_app("workspace", env)


def has_regression_test() -> bool:
    """True if the workspace's test suite passes as shipped and fails once the incident's
    code change is put back. That is what a regression test for this incident does."""
    this = scenario()
    if not this.break_patch or _run_tests(WORKSPACE) != 0:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        broken = Path(tmp) / "service"
        workspace.build(broken, this.break_patch, this.changelog_entry)
        shutil.rmtree(broken / "tests", ignore_errors=True)
        shutil.copytree(WORKSPACE / "tests", broken / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        return _run_tests(broken) not in (0, 5)  # 5: no tests collected


def _run_tests(service_dir: Path) -> int:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"],
            cwd=service_dir, env=env, capture_output=True, timeout=180,
        ).returncode
    except subprocess.TimeoutExpired:
        return 1


# --- Postgres ----------------------------------------------------------------


def psql(sql: str) -> str:
    return stack.psql(sql)


def psql_background(sql: str) -> subprocess.Popen:
    """Run SQL in its own session without waiting for it."""
    return subprocess.Popen(
        ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "assist", "-d", "assist", "-c", sql],
        cwd=stack.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


# --- mock model API and network faults ---------------------------------------


def mock_reset() -> None:
    httpx.post(f"{stack.MOCKLLM_URL}/admin/reset", timeout=10).raise_for_status()


def mock_faults(**config) -> None:
    httpx.post(f"{stack.MOCKLLM_URL}/admin/faults", json=config, timeout=10).raise_for_status()


def mock_stats() -> dict:
    return httpx.get(f"{stack.MOCKLLM_URL}/admin/stats", timeout=10).json()


def mock_requests(kind: str | None = None) -> list[dict]:
    """Requests the mock model API received since the last reset: [{'kind', 'model', 't', 'key'}].
    Retries of one call share a key."""
    requests = httpx.get(f"{stack.MOCKLLM_URL}/admin/requests", timeout=10).json()
    return [request for request in requests if kind is None or request["kind"] == kind]


def set_toxic(proxy: str, name: str, type: str, attributes: dict, stream: str = "downstream") -> None:
    """Add or replace a toxiproxy toxic on one of the proxies: mockllm, postgres, redis."""
    base = f"{stack.TOXIPROXY_URL}/proxies/{proxy}/toxics"
    httpx.delete(f"{base}/{name}", timeout=10)
    body = {"name": name, "type": type, "stream": stream, "attributes": attributes}
    httpx.post(base, json=body, timeout=10).raise_for_status()


def remove_toxic(proxy: str, name: str) -> None:
    httpx.delete(f"{stack.TOXIPROXY_URL}/proxies/{proxy}/toxics/{name}", timeout=10)


def redis(*args: str) -> str:
    """Run a redis-cli command against the lab's Redis (not through toxiproxy)."""
    return stack.compose("exec", "-T", "redis", "redis-cli", *args).stdout.strip()


@dataclass
class StreamTiming:
    status: int
    headers: dict
    first_token_s: float | None  # seconds until the first token event arrived
    total_s: float
    arrival_times: list[float]  # arrival time of each token event
    text: str


def stream_answer(base_url: str, question: str, **params) -> StreamTiming:
    """Read /ask/stream and record when each token event arrives."""
    started = time.perf_counter()
    arrivals, parts, event = [], [], None
    with httpx.stream("GET", f"{base_url}/ask/stream", params={"question": question, **params}, timeout=60) as response:
        for line in response.iter_lines():
            if line.startswith("event: "):
                event = line[len("event: "):]
            elif line.startswith("data: ") and event == "token":
                arrivals.append(time.perf_counter() - started)
                parts.append(json.loads(line[len("data: "):])["text"])
        status, headers = response.status_code, {k.lower(): v for k, v in response.headers.items()}
    return StreamTiming(status, headers, arrivals[0] if arrivals else None, time.perf_counter() - started, arrivals, "".join(parts))


def metrics_text() -> str:
    return httpx.get(f"{APP_URL}/metrics", timeout=10).text

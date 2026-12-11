"""Deterministic background traffic so logs, traces and dashboards have something to show."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx

from evals.run_eval import EvalReport, load_golden, push_metrics, run_eval, run_extract_eval
from lab.paths import DATA
from lab.stack import APP_URL, PUSHGATEWAY_URL

REQUESTS_PER_SECOND = 12
REQUEST_TIMEOUT_S = 8
HEALTH_PROBE_INTERVAL_S = 0.25
SESSIONS = 40  # conversation ids the load cycles through


@dataclass
class Sample:
    route: str
    outcome: str  # HTTP status code, or the name of the client-side error
    seconds: float


def _plan(run_id: str) -> list[tuple[str, str, dict]]:
    """The fixed request sequence that the load cycles through.

    Roughly: half of the questions may be served from the answer cache, an eighth
    bypass it, a quarter open new conversations and an eighth continue one of five
    long-lived support-desk conversations (conversations are never cached).
    """
    tickets = [json.loads(line) for line in (DATA / "tickets.jsonl").read_text().splitlines()]
    plan: list[tuple[str, str, dict]] = []
    for n, case in enumerate(load_golden()):
        ask = {"question": case["question"], "tenant_id": case["tenant_id"]}
        if n % 8 == 5:
            ask["session_id"] = f"agent-desk-{n % 5 + 1:02d}"  # five long-lived support-desk conversations
        elif n % 4 == 1:
            ask["use_cache"] = False
        elif n % 4 == 3:
            ask["session_id"] = f"conv-{run_id}-{n % SESSIONS:02d}"  # new conversations every run
        plan.append(("POST", "/ask", {"json": ask}))
        if n % 8 == 3:
            plan.append(("POST", "/extract", {"json": {"text": tickets[(n // 8) % len(tickets)]["text"]}}))
        if n % 10 == 7:
            plan.append(("GET", "/ask/stream", {"params": {"question": case["question"], "tenant_id": case["tenant_id"]}}))
    return plan


def _send(client: httpx.Client, method: str, path: str, kwargs: dict) -> Sample:
    started = time.perf_counter()
    try:
        outcome = str(client.request(method, path, **kwargs).status_code)
    except httpx.HTTPError as exc:
        outcome = type(exc).__name__
    return Sample(path, outcome, time.perf_counter() - started)


def _probe_health(stop: threading.Event, samples: list[Sample]) -> None:
    # Own connection, like a real health checker: the server closes a connection after a
    # request crashes, which must not be counted against /health.
    with httpx.Client(base_url=APP_URL, timeout=3) as client:
        while not stop.is_set():
            samples.append(_send(client, "GET", "/health", {}))
            stop.wait(HEALTH_PROBE_INTERVAL_S)


def run_load(duration_s: float) -> list[Sample]:
    """Send the request plan at a steady rate for duration_s while probing /health.

    Requests that have not started when the time is up are dropped, so a stalled
    service cannot make the load run long.
    """
    plan = _plan(run_id=f"{int(time.time()) % 1000000:06d}")
    samples: list[Sample] = []
    stop = threading.Event()
    with httpx.Client(base_url=APP_URL, timeout=REQUEST_TIMEOUT_S) as client:
        prober = threading.Thread(target=_probe_health, args=(stop, samples), daemon=True)
        prober.start()
        pool = ThreadPoolExecutor(16)
        started = time.monotonic()
        futures = []
        for n in range(int(duration_s * REQUESTS_PER_SECOND)):
            delay = started + n / REQUESTS_PER_SECOND - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            futures.append(pool.submit(_send, client, *plan[n % len(plan)]))
        time.sleep(1)  # let the last requests start before dropping whatever is still queued
        pool.shutdown(wait=True, cancel_futures=True)
        stop.set()
        prober.join()
    samples.extend(future.result() for future in futures if not future.cancelled())
    dropped = sum(future.cancelled() for future in futures)
    samples.extend(Sample("(not sent)", "dropped", 0.0) for _ in range(dropped))
    return samples


def summarize(samples: list[Sample]) -> list[dict]:
    """Per-route request counts and latency percentiles."""
    rows = []
    for route in sorted({sample.route for sample in samples}):
        group = [sample for sample in samples if sample.route == route]
        durations = sorted(sample.seconds for sample in group)
        rows.append({
            "route": route,
            "requests": len(group),
            "ok": sum(sample.outcome == "200" for sample in group),
            "p50_s": durations[len(durations) // 2],
            "p95_s": durations[min(len(durations) - 1, int(len(durations) * 0.95))],
            "max_s": durations[-1],
        })
    return rows


def publish_eval() -> EvalReport | None:
    """Run the evals and push the results to the dashboard. None if the service is unreachable."""
    try:
        report = run_eval(APP_URL)
        push_metrics(report, PUSHGATEWAY_URL, run_extract_eval(APP_URL))
        return report
    except httpx.HTTPError:
        return None

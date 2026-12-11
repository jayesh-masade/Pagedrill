"""Web console for the lab: `lab console`, then http://localhost:8900.

A thin layer over lab.engine. Long operations (start, ship, traffic, reset) run
one at a time in a background thread; the page polls /api/state for progress.
"""
import asyncio
import json
import sys
import threading
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from lab import engine, load, stack
from lab.engine import LabError
from lab.paths import ROOT, SHIP_LOG
from lab.scenario import ScenarioError, list_ids
from lab.scenario import load as load_scenario
from lab.workspace import PatchError

INDEX_HTML = Path(__file__).with_name("index.html")
LOG_TAIL_LINES = 200

app = FastAPI(title="Pagedrill console", docs_url=None, redoc_url=None, openapi_url=None)


# --- background jobs ---------------------------------------------------------


@dataclass
class Job:
    kind: str
    status: str = "running"  # running | done | failed
    steps: list[dict] = field(default_factory=list)
    result: dict | None = None
    error: str | None = None
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None


_job: Job | None = None
_job_lock = threading.Lock()


def _on_step(message: str, status: str) -> None:
    job = _job
    if job is None or job.status != "running":
        return
    if status == "running":
        job.steps.append({"message": message, "status": status})
    elif job.steps:
        job.steps[-1]["status"] = status


engine.progress_listeners.append(_on_step)


def _run(job: Job, work: Callable[[], dict | None]) -> None:
    try:
        job.result = work()
        job.status = "done"
    except (LabError, ScenarioError, PatchError) as exc:
        job.error, job.status = str(exc), "failed"
    except Exception as exc:  # an engine bug or a broken environment; show it and keep serving
        traceback.print_exc(file=sys.stderr)
        job.error, job.status = f"{type(exc).__name__}: {exc}", "failed"
    job.finished_at = time.time()


def start_job(kind: str, work: Callable[[], dict | None]) -> Job:
    global _job
    with _job_lock:
        if _job is not None and _job.status == "running":
            raise HTTPException(409, f"'{_job.kind}' is still running")
        _job = Job(kind)
        threading.Thread(target=_run, args=(_job, work), daemon=True).start()
        return _job


def _require_idle() -> None:
    if _job is not None and _job.status == "running":
        raise HTTPException(409, f"'{_job.kind}' is still running")


def require_console_header(x_lab_console: str | None = Header(None)) -> None:
    """Browsers cannot add this header to a cross-site form post, so other sites cannot drive the lab."""
    if x_lab_console != "1":
        raise HTTPException(403, "missing X-Lab-Console header")


# --- state -------------------------------------------------------------------


def _attempt_view(attempt: dict | None) -> dict | None:
    if attempt is None:
        return None
    keys = ("attempt", "at", "score", "elapsed_s", "over_time", "hints_used", "solution_viewed", "diff", "tiers",
            "service_healthy")
    return {key: attempt.get(key) for key in keys}


def _active_view() -> dict | None:
    state = engine.read_state()
    if not state:
        return None
    scenario = load_scenario(state["scenario"])
    report = engine.read_report(scenario.id)
    attempts = report["attempts"] if report else []
    in_session = [a for a in attempts if datetime.fromisoformat(a["at"]).timestamp() >= state["started_at"] - 1]
    return {
        "id": scenario.id,
        "title": scenario.title,
        "severity": scenario.severity,
        "alert": scenario.alert,
        "guide": scenario.guide,
        "started_at": state["started_at"],
        "deadline": state["deadline"],
        "timebox_minutes": scenario.timebox_minutes,
        "hints": scenario.hints[: state["hints_used"]],
        "hints_total": len(scenario.hints),
        "solution_viewed": state["solution_viewed"],
        "tiers": [{"id": t.id, "name": t.name, "weight": t.weight} for t in scenario.tiers],
        "max_score": scenario.max_score,
        "last_attempt": _attempt_view(in_session[-1] if in_session else None),
        "attempts_this_session": len(in_session),
    }


def _scenarios_view() -> list[dict]:
    rows = []
    for scenario_id in list_ids():
        scenario = load_scenario(scenario_id)
        report = engine.read_report(scenario_id)
        best = report["best"] if report else None
        rows.append({
            "id": scenario.id,
            "title": scenario.title,
            "severity": scenario.severity,
            "timebox_minutes": scenario.timebox_minutes,
            "max_score": scenario.max_score,
            "best_score": best["score"] if best else None,
            "best_time_s": best["elapsed_s"] if best else None,
            "attempts": len(report["attempts"]) if report else 0,
        })
    return rows


@app.get("/api/state")
def get_state() -> dict:
    return {
        "now": time.time(),
        "active": _active_view(),
        "scenarios": _scenarios_view(),
        "job": asdict(_job) if _job else None,
        "links": {
            "Grafana": stack.GRAFANA_URL,
            "Jaeger": f"{stack.JAEGER_URL}/search?service=assist-api",
            "Prometheus": "http://localhost:9090",
            "Service API": f"{stack.APP_URL}/docs",
        },
    }


# --- actions -----------------------------------------------------------------


class StartRequest(BaseModel):
    id: str
    timer: bool = True


class LoadRequest(BaseModel):
    seconds: float = Field(10, ge=1, le=60)


@app.post("/api/start", dependencies=[Depends(require_console_header)])
def post_start(request: StartRequest) -> dict:
    load_scenario(request.id)  # fail fast on an unknown id
    start_job("start", lambda: engine.start(request.id, timer=request.timer) and None)
    return {"started": request.id}


@app.post("/api/ship", dependencies=[Depends(require_console_header)])
def post_ship() -> dict:
    engine.active()

    def work() -> dict:
        scenario, _, attempt, report = engine.ship()
        return {
            "attempt": _attempt_view(attempt),
            "max_score": scenario.max_score,
            "best": _attempt_view(report["best"]),
            "attempts": len(report["attempts"]),
        }

    start_job("ship", work)
    return {"shipping": True}


@app.post("/api/load", dependencies=[Depends(require_console_header)])
def post_load(request: LoadRequest) -> dict:
    start_job("traffic", lambda: {"rows": load.summarize(load.run_load(request.seconds)), "seconds": request.seconds})
    return {"seconds": request.seconds}


@app.post("/api/reset", dependencies=[Depends(require_console_header)])
def post_reset() -> dict:
    start_job("reset", lambda: engine.reset(teardown=False))
    return {"resetting": True}


@app.post("/api/hint", dependencies=[Depends(require_console_header)])
def post_hint() -> dict:
    _require_idle()
    number, total, text = engine.hint()
    return {"number": number, "total": total, "text": text}


@app.post("/api/solve", dependencies=[Depends(require_console_header)])
def post_solve() -> dict:
    _require_idle()
    scenario, patch, postmortem = engine.solve()
    return {"id": scenario.id, "patch": patch, "postmortem": postmortem}


@app.get("/api/ship/details", response_class=PlainTextResponse)
def get_ship_details() -> str:
    return SHIP_LOG.read_text() if SHIP_LOG.exists() else "No checks have run yet."


@app.exception_handler(LabError)
@app.exception_handler(ScenarioError)
async def lab_error_handler(request: Request, exc: Exception) -> PlainTextResponse:
    return PlainTextResponse(str(exc), status_code=400)


# --- log tail ----------------------------------------------------------------


def split_docker_timestamp(raw: str) -> tuple[str, str]:
    """Split a `docker logs -t` line into (timestamp, text)."""
    timestamp, _, text = raw.rstrip("\n").partition(" ")
    return timestamp, text


async def _follow_logs(service: str):
    """Yield log lines of a compose service forever, surviving container restarts."""
    last_timestamp = None
    while True:
        window = ["--since", last_timestamp] if last_timestamp else ["--tail", str(LOG_TAIL_LINES)]
        process = await asyncio.create_subprocess_exec(
            "docker", "compose", "logs", "--follow", "--timestamps", "--no-log-prefix", *window, service,
            cwd=ROOT, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=4 * 1024 * 1024,
        )
        try:
            async for raw in process.stdout:
                timestamp, text = split_docker_timestamp(raw.decode(errors="replace"))
                if last_timestamp and timestamp <= last_timestamp:
                    continue  # already sent before the container restarted
                last_timestamp = timestamp
                yield text
        finally:
            if process.returncode is None:
                process.kill()
            await process.wait()
        await asyncio.sleep(1)  # the container stopped or is being recreated; pick up where we left off


@app.get("/api/logs/stream")
async def stream_logs(service: Literal["app", "postgres"] = "app") -> StreamingResponse:
    async def events():
        yield "retry: 2000\n\n"
        async for line in _follow_logs(service):
            yield f"data: {json.dumps(line)}\n\n"

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(INDEX_HTML, media_type="text/html", headers={"Cache-Control": "no-store"})

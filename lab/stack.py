"""Control of the docker compose stack: start, stop, reset, swap the app's source tree."""
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone

import httpx

from lab.paths import APP_ENV_FILE, ROOT, STATE_DIR

APP_URL = "http://localhost:8000"
EDGE_URL = "http://localhost:8080"  # the same service through the nginx edge proxy
MOCKLLM_URL = "http://localhost:8001"
TOXIPROXY_URL = "http://localhost:8474"
PUSHGATEWAY_URL = "http://localhost:9091"
GRAFANA_URL = "http://localhost:3000"
JAEGER_URL = "http://localhost:16686"

INFRA_SERVICES = ["postgres", "redis", "mockllm", "toxiproxy", "edge", "jaeger", "prometheus", "pushgateway", "grafana"]
APP_DIRS = {"pristine": "/srv/app", "workspace": "/srv/workspace"}


def compose(*args: str, check: bool = True, input: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True, check=check, input=input
    )


def up_infra() -> None:
    """Start everything except the app and wait until it is healthy."""
    compose("up", "-d", "--wait", *INFRA_SERVICES)


def is_running() -> bool:
    result = compose("ps", "--services", "--status", "running", check=False)
    return result.returncode == 0 and set(INFRA_SERVICES) <= set(result.stdout.split())


def down(volumes: bool = True) -> None:
    compose("down", *(["-v"] if volumes else []))


def stop_app() -> None:
    compose("stop", "-t", "3", "app", check=False)


def _app_container_state() -> str:
    result = compose("ps", "-a", "--format", "json", "app", check=False)
    for line in result.stdout.splitlines():
        try:
            return json.loads(line).get("State", "")
        except json.JSONDecodeError:
            continue
    return "missing"


def app_healthy() -> bool:
    try:
        return httpx.get(f"{APP_URL}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def wait_app_healthy(timeout_s: float = 30) -> bool:
    """Wait for /health to answer 200. Returns False early if the container exits."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if app_healthy():
            return True
        if _app_container_state() in ("exited", "dead"):
            return False
        time.sleep(0.3)
    return False


def start_app(source: str, env: dict[str, str] | None = None, timeout_s: float = 30) -> bool:
    """(Re)create the app container serving `source` ('pristine' or 'workspace').

    `env` adds environment overrides for this run only. Returns whether the app became healthy.
    """
    STATE_DIR.mkdir(exist_ok=True)
    lines = [f"APP_DIR={APP_DIRS[source]}", *(f"{key}={value}" for key, value in (env or {}).items())]
    APP_ENV_FILE.write_text("\n".join(lines) + "\n")
    compose("up", "-d", "--force-recreate", "--no-deps", "app")
    return wait_app_healthy(timeout_s)


def psql(sql: str) -> str:
    result = compose(
        "exec", "-T", "postgres", "psql", "-U", "assist", "-d", "assist", "-v", "ON_ERROR_STOP=1", "-At", "-c", sql
    )
    return result.stdout.strip()


def reset_data() -> None:
    """Empty Postgres (schema and all) and Redis. The app must be stopped."""
    psql("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    psql("ALTER DATABASE assist RESET ALL;")
    compose("exec", "-T", "redis", "redis-cli", "FLUSHALL")


def reset_faults() -> None:
    """Clear mock model faults and counters, remove all toxics, re-enable all proxies."""
    httpx.post(f"{MOCKLLM_URL}/admin/reset", timeout=10).raise_for_status()
    httpx.post(f"{TOXIPROXY_URL}/reset", timeout=10).raise_for_status()


def restart_jaeger() -> None:
    """Jaeger keeps traces in memory, so a restart clears them."""
    compose("restart", "jaeger")


def inject_logs(entries: list[dict]) -> None:
    """Write seeded log entries into the app container's log stream.

    Each entry may carry `offset_s` (seconds relative to now, usually negative),
    which is turned into the `ts` field.
    """
    now = datetime.now(timezone.utc)
    lines = []
    for entry in entries:
        entry = dict(entry)
        ts = now + timedelta(seconds=entry.pop("offset_s", 0))
        lines.append(json.dumps({"ts": ts.isoformat(timespec="milliseconds"), **entry}))
    if lines:
        compose("exec", "-T", "app", "sh", "-c", "cat >> /proc/1/fd/1", input="\n".join(lines) + "\n", check=False)

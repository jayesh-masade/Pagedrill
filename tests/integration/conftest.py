"""Fixtures for tests that run against the docker compose stack (`make up`)."""
import time

import httpx
import pytest

from lab import engine
from lab import stack as lab_stack

APP_URL = "http://localhost:8000"
MOCKLLM_URL = "http://localhost:8001"
TOXIPROXY_URL = "http://localhost:8474"
JAEGER_URL = "http://localhost:16686"
PROMETHEUS_URL = "http://localhost:9090"
PUSHGATEWAY_URL = "http://localhost:9091"
GRAFANA_URL = "http://localhost:3000"


def pytest_collection_modifyitems(items):
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)


def wait_for(check, timeout_s: float = 30, interval_s: float = 0.5):
    """Poll `check` until it returns a truthy value; return that value."""
    deadline = time.monotonic() + timeout_s
    while True:
        value = check()
        if value or time.monotonic() > deadline:
            return value
        time.sleep(interval_s)


@pytest.fixture(scope="session")
def stack_up():
    """Require running containers and no incident in progress (these tests reset everything)."""
    if engine.read_state():
        pytest.exit("An incident is active. Finish it or run `lab reset` before the tests.", returncode=2)
    if not lab_stack.is_running():
        pytest.exit("The stack is not running. Start it with `make up`.", returncode=2)


@pytest.fixture(scope="module")
def stack(stack_up):
    """The healthy baseline: pristine service, fresh data, corpus loaded, no faults."""
    engine.restore_baseline()


@pytest.fixture
def app(stack):
    with httpx.Client(base_url=APP_URL, timeout=30) as client:
        yield client


@pytest.fixture
def mockllm(stack):
    """Mock model API client; faults and counters are cleared before and after each test."""
    with httpx.Client(base_url=MOCKLLM_URL, timeout=30) as client:
        client.post("/admin/reset").raise_for_status()
        yield client
        client.post("/admin/reset").raise_for_status()

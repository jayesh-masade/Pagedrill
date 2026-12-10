"""Prometheus metrics and the request-level observability middleware."""
import logging
import time
import uuid

from prometheus_client import Counter, Histogram

from assist.logs import request_id_var

log = logging.getLogger("assist.access")

REQUESTS = Counter("assist_requests_total", "HTTP requests", ["route", "status"])
REQUEST_DURATION = Histogram(
    "assist_request_duration_seconds",
    "HTTP request duration",
    ["route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
LLM_ATTEMPTS = Counter("assist_llm_attempts_total", "Upstream model API attempts", ["kind", "outcome"])
LLM_ATTEMPTS_PER_CALL = Histogram(
    "assist_llm_attempts_per_call",
    "Attempts needed per upstream model API call",
    ["kind"],
    buckets=(1, 2, 3, 4, 5, 6, 8, 10),
)
LLM_TOKENS = Histogram(
    "assist_llm_tokens",
    "Tokens per chat completion",
    ["type"],
    buckets=(16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192),
)
CACHE_REQUESTS = Counter("assist_cache_requests_total", "Cache lookups", ["cache", "result"])

_QUIET_ROUTES = {"/health", "/metrics"}


class ObservabilityMiddleware:
    """Assigns a request id, records request metrics and writes the access log."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        request_id = headers.get(b"x-request-id", b"").decode() or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        status = 500
        started = time.perf_counter()

        async def send_wrapper(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-request-id", request_id.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.perf_counter() - started
            route = getattr(scope.get("route"), "path", "unmatched")
            REQUESTS.labels(route, str(status)).inc()
            REQUEST_DURATION.labels(route).observe(duration)
            if route not in _QUIET_ROUTES:
                log.info(
                    "request",
                    extra={
                        "method": scope["method"],
                        "route": route,
                        "status": status,
                        "duration_ms": round(duration * 1000, 1),
                    },
                )
            request_id_var.reset(token)

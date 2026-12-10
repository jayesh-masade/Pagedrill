"""Fault injection state, controlled through the /admin endpoints."""
import math
import time
from collections import Counter, deque
from typing import Literal

from pydantic import BaseModel, Field


class RateLimit(BaseModel):
    limit: int = Field(ge=0, description="Requests accepted per window")
    window_s: float = Field(gt=0)
    count_rejected: bool = Field(
        False,
        description="Sliding window in which rejected requests also use up quota, "
        "so a client that keeps hammering stays rate limited",
    )


class FaultConfig(BaseModel):
    scope: Literal["all", "chat", "embeddings", "rerank"] = "all"
    latency_ms: int = Field(0, ge=0, description="Added latency per request")
    hang: bool = Field(False, description="Never respond")
    hang_next: int = Field(0, ge=0, description="Never respond to the next N requests")
    omit_json_keys: list[str] = Field(default_factory=list, description="Leave these keys out of JSON-mode output")
    truncate_tokens: int | None = Field(None, ge=1, description="Cap completion length")
    fail_next: int = Field(0, ge=0, description="Reject the next N requests with 429")
    rate_limit: RateLimit | None = None
    retry_after_s: int | None = Field(None, ge=0, description="Fixed Retry-After; default is time left in window")
    stream_chunk_delay_ms: int = Field(10, ge=0)


class FaultState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.config = FaultConfig()
        self.stats: Counter[str] = Counter()
        self.requests: deque[dict] = deque(maxlen=5000)
        self._window_start = 0.0
        self._window_count = 0
        self._recent: deque[float] = deque()

    def configure(self, config: FaultConfig) -> None:
        self.config = config
        self._window_start = 0.0
        self._window_count = 0
        self._recent = deque()

    def applies_to(self, kind: str) -> bool:
        return self.config.scope in ("all", kind)

    def check_rate_limit(self) -> int | None:
        """Return Retry-After seconds if this request must be rejected, else None."""
        config = self.config
        if config.fail_next > 0:
            config.fail_next -= 1
            return config.retry_after_s if config.retry_after_s is not None else 1
        if config.rate_limit is None:
            return None
        now = time.monotonic()
        if config.rate_limit.count_rejected:
            while self._recent and now - self._recent[0] >= config.rate_limit.window_s:
                self._recent.popleft()
            over_limit = len(self._recent) >= config.rate_limit.limit
            self._recent.append(now)
            if not over_limit:
                return None
            if config.retry_after_s is not None:
                return config.retry_after_s
            return max(1, math.ceil(config.rate_limit.window_s))
        if now - self._window_start >= config.rate_limit.window_s:
            self._window_start = now
            self._window_count = 0
        if self._window_count < config.rate_limit.limit:
            self._window_count += 1
            return None
        if config.retry_after_s is not None:
            return config.retry_after_s
        return max(1, math.ceil(config.rate_limit.window_s - (now - self._window_start)))


state = FaultState()

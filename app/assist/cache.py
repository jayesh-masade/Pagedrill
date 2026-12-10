"""Redis-backed caches. The cache is best effort: Redis errors never fail a request."""
import hashlib
import json
import logging
from typing import Any

import redis.asyncio as redis
from redis.exceptions import RedisError

from assist.config import Settings
from assist.metrics import CACHE_REQUESTS

log = logging.getLogger("assist.cache")


def make_key(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


class Cache:
    def __init__(self, settings: Settings):
        self._redis = redis.from_url(
            settings.redis_url,
            socket_timeout=settings.redis_timeout_s,
            socket_connect_timeout=settings.redis_timeout_s,
            decode_responses=True,
        )

    async def get(self, cache: str, key: str) -> Any | None:
        try:
            raw = await self._redis.get(f"{cache}:{key}")
        except (RedisError, OSError) as exc:
            log.warning("cache_error", extra={"cache": cache, "op": "get", "error": repr(exc)})
            raw = None
        CACHE_REQUESTS.labels(cache, "hit" if raw is not None else "miss").inc()
        return json.loads(raw) if raw is not None else None

    async def set(self, cache: str, key: str, value: Any, ttl_s: int) -> None:
        try:
            await self._redis.set(f"{cache}:{key}", json.dumps(value), ex=ttl_s)
        except (RedisError, OSError) as exc:
            log.warning("cache_error", extra={"cache": cache, "op": "set", "error": repr(exc)})

    async def corpus_version(self, tenant_id: str) -> int:
        """Version counter per tenant; part of answer cache keys so ingests invalidate them."""
        try:
            return int(await self._redis.get(f"corpus_version:{tenant_id}") or 0)
        except (RedisError, OSError) as exc:
            log.warning("cache_error", extra={"cache": "corpus_version", "op": "get", "error": repr(exc)})
            return 0

    async def bump_corpus_version(self, tenant_id: str) -> None:
        try:
            await self._redis.incr(f"corpus_version:{tenant_id}")
        except (RedisError, OSError) as exc:
            log.warning("cache_error", extra={"cache": "corpus_version", "op": "incr", "error": repr(exc)})

    async def ping(self) -> bool:
        try:
            return bool(await self._redis.ping())
        except (RedisError, OSError):
            return False

    async def close(self) -> None:
        await self._redis.aclose()

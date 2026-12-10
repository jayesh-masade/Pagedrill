import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from assist import __version__
from assist.rag import Services
from assist.routes import get_services

router = APIRouter()


async def _postgres_ok(services: Services) -> bool:
    try:
        async with asyncio.timeout(1.0):
            return await services.pool.fetchval("SELECT 1") == 1
    except Exception:
        return False


@router.get("/health")
async def health(response: Response, services: Annotated[Services, Depends(get_services)]) -> dict:
    postgres, redis = await asyncio.gather(_postgres_ok(services), services.cache.ping())
    # Redis is only a cache, so losing it degrades the service without making it unhealthy.
    if not postgres:
        response.status_code = 503
    status = "ok" if postgres and redis else "degraded" if postgres else "unhealthy"
    return {
        "status": status,
        "version": __version__,
        "checks": {"postgres": "ok" if postgres else "failed", "redis": "ok" if redis else "failed"},
    }


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

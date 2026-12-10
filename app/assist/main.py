"""Application entry point: `uvicorn assist.main:app`."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from assist import __version__, db
from assist.cache import Cache
from assist.config import get_settings
from assist.llm import LLMClient, LLMError, LLMRateLimited
from assist.logs import setup_logging
from assist.metrics import ObservabilityMiddleware
from assist.rag import Services
from assist.routes import ask, extract, health, ingest
from assist.telemetry import setup_tracing

log = logging.getLogger("assist")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await db.migrate(settings)
    pool = await db.create_pool(settings)
    cache = Cache(settings)
    llm = LLMClient(settings)
    app.state.services = Services(settings=settings, pool=pool, cache=cache, llm=llm)
    log.info(
        "startup",
        extra={
            "version": __version__,
            "chat_model": settings.chat_model,
            "embedding_model": settings.embedding_model,
        },
    )
    yield
    await llm.close()
    await cache.close()
    await pool.close()


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)
    app = FastAPI(title="Halyard Assist API", version=__version__, lifespan=lifespan)
    app.add_middleware(ObservabilityMiddleware)
    setup_tracing(app, settings)  # added last so the server span wraps the access log

    app.include_router(health.router)
    app.include_router(ingest.router)
    app.include_router(ask.router)
    app.include_router(extract.router)

    @app.exception_handler(LLMError)
    async def llm_error_handler(request: Request, exc: LLMError) -> JSONResponse:
        headers = {}
        if isinstance(exc, LLMRateLimited) and exc.retry_after is not None:
            headers["Retry-After"] = str(int(exc.retry_after) + 1)
        return JSONResponse({"detail": str(exc)}, status_code=exc.status_code, headers=headers)

    return app


app = create_app()

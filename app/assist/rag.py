"""Question answering over the knowledge base."""
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass

import asyncpg
from pydantic import BaseModel, Field

from assist.cache import Cache, make_key
from assist.config import Settings
from assist.llm import ChatResult, LLMClient
from assist.logs import current_trace_id
from assist.prompts import build_ask_messages, fit_to_budget
from assist.retrieval import Chunk, retrieve
from assist.telemetry import tracer
from assist.text import normalize_question

log = logging.getLogger("assist.rag")


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    tenant_id: str = "docs"
    top_k: int | None = Field(None, ge=1, le=20)
    session_id: str | None = None
    use_cache: bool = True


class Source(BaseModel):
    doc_id: str
    title: str
    similarity: float
    score: float


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    finish_reason: str
    usage: Usage
    cached: bool = False
    trace_id: str | None = None


@dataclass
class Services:
    """Shared clients, created once at startup."""

    settings: Settings
    pool: asyncpg.Pool
    cache: Cache
    llm: LLMClient


def _sources(chunks: list[Chunk]) -> list[Source]:
    return [
        Source(doc_id=c.doc_id, title=c.title, similarity=round(c.similarity, 4), score=round(c.score, 4))
        for c in chunks
    ]


async def _load_history(pool: asyncpg.Pool, session_id: str | None, turns: int) -> list[dict]:
    if not session_id:
        return []
    with tracer.start_as_current_span("history") as span:
        rows = await pool.fetch(
            "SELECT role, content FROM messages WHERE session_id = $1 ORDER BY id DESC LIMIT $2",
            session_id,
            turns * 2,
        )
        span.set_attribute("history.messages", len(rows))
    return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]


async def _save_turn(pool: asyncpg.Pool, session_id: str | None, question: str, answer: str) -> None:
    if not session_id:
        return
    await pool.executemany(
        "INSERT INTO messages (session_id, role, content) VALUES ($1, $2, $3)",
        [(session_id, "user", question), (session_id, "assistant", answer)],
    )


async def _prepare(request: AskRequest, services: Services) -> tuple[list[Chunk], list[dict]]:
    """Retrieve context and build the chat messages for a question."""
    settings = services.settings
    chunks = await retrieve(
        request.question,
        tenant_id=request.tenant_id,
        top_k=request.top_k or settings.default_top_k,
        pool=services.pool,
        llm=services.llm,
        cache=services.cache,
        settings=settings,
    )
    chunks = fit_to_budget(chunks, settings.context_token_budget)
    history = await _load_history(services.pool, request.session_id, settings.history_turns)
    return chunks, build_ask_messages(request.question, chunks, history)


async def answer_question(request: AskRequest, services: Services) -> AskResponse:
    settings = services.settings
    cache_key = None
    if request.use_cache and not request.session_id:
        cache_key = make_key(
            request.tenant_id,
            await services.cache.corpus_version(request.tenant_id),
            normalize_question(request.question),
            request.top_k or settings.default_top_k,
            settings.chat_model,
            settings.embedding_model,
        )
        cached = await services.cache.get("answer", cache_key)
        if cached is not None:
            return AskResponse(**{**cached, "cached": True, "trace_id": current_trace_id()})

    chunks, messages = await _prepare(request, services)
    result = await services.llm.chat(messages, max_tokens=settings.ask_max_tokens)
    await _save_turn(services.pool, request.session_id, request.question, result.content)

    response = AskResponse(
        answer=result.content,
        sources=_sources(chunks),
        finish_reason=result.finish_reason,
        usage=Usage(prompt_tokens=result.prompt_tokens, completion_tokens=result.completion_tokens),
        trace_id=current_trace_id(),
    )
    if cache_key is not None and result.finish_reason == "stop":
        await services.cache.set(
            "answer", cache_key, response.model_dump(exclude={"cached", "trace_id"}), settings.answer_cache_ttl_s
        )
    return response


async def stream_answer(
    request: AskRequest, services: Services
) -> tuple[list[Source], AsyncIterator[str | ChatResult]]:
    """Retrieve context, then return the sources and a stream of answer text.

    Retrieval runs before the first byte is sent, so retrieval failures surface
    as a normal HTTP error rather than a broken stream.
    """
    chunks, messages = await _prepare(request, services)

    async def generate() -> AsyncIterator[str | ChatResult]:
        async for item in services.llm.chat_stream(messages, max_tokens=services.settings.ask_max_tokens):
            if isinstance(item, ChatResult):
                await _save_turn(services.pool, request.session_id, request.question, item.content)
            yield item

    return _sources(chunks), generate()

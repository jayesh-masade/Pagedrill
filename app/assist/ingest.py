"""Document ingestion: chunk, embed and store."""
import logging

import asyncpg
from pydantic import BaseModel, Field

from assist.cache import Cache
from assist.config import Settings
from assist.llm import LLMClient
from assist.telemetry import tracer
from assist.text import chunk_text

log = logging.getLogger("assist.ingest")


class Document(BaseModel):
    id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    title: str
    body: str = Field(min_length=1)


async def ingest_documents(
    documents: list[Document], *, pool: asyncpg.Pool, llm: LLMClient, cache: Cache, settings: Settings
) -> int:
    """Store documents, replacing any existing version. Returns the number of chunks written."""
    rows: list[tuple[str, str, int, str]] = []
    for document in documents:
        for index, content in enumerate(chunk_text(document.body, settings.chunk_max_words)):
            rows.append((document.id, document.tenant_id, index, content))

    embeddings: list[list[float]] = []
    with tracer.start_as_current_span("embed") as span:
        span.set_attribute("embedding.model", settings.embedding_model)
        span.set_attribute("embedding.input_count", len(rows))
        for start in range(0, len(rows), settings.embed_batch_size):
            batch = rows[start : start + settings.embed_batch_size]
            texts = [content for _, _, _, content in batch]
            embeddings.extend(await llm.embed(texts, model=settings.embedding_model))

    async with pool.acquire() as conn, conn.transaction():
        await conn.executemany(
            """
            INSERT INTO documents (id, tenant_id, title, body) VALUES ($1, $2, $3, $4)
            ON CONFLICT (id) DO UPDATE
            SET tenant_id = EXCLUDED.tenant_id, title = EXCLUDED.title, body = EXCLUDED.body, updated_at = now()
            """,
            [(d.id, d.tenant_id, d.title, d.body) for d in documents],
        )
        await conn.execute("DELETE FROM chunks WHERE doc_id = ANY($1::text[])", [d.id for d in documents])
        await conn.executemany(
            "INSERT INTO chunks (doc_id, tenant_id, chunk_index, content, embedding) VALUES ($1, $2, $3, $4, $5)",
            [(*row, embedding) for row, embedding in zip(rows, embeddings, strict=True)],
        )

    tenants = sorted({d.tenant_id for d in documents})
    for tenant_id in tenants:
        await cache.bump_corpus_version(tenant_id)
    log.info(
        "ingest",
        extra={
            "documents": len(documents),
            "chunks": len(rows),
            "tenants": tenants,
            "embedding_model": settings.embedding_model,
        },
    )
    return len(rows)

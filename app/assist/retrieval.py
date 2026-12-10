"""Retrieval pipeline: embed the query, vector search in pgvector, rerank."""
import logging
from dataclasses import dataclass, replace

import asyncpg

from assist.cache import Cache, make_key
from assist.config import Settings
from assist.llm import LLMClient
from assist.telemetry import tracer
from assist.text import keywords

log = logging.getLogger("assist.retrieval")


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    title: str
    content: str
    similarity: float
    score: float = 0.0


async def embed_query(question: str, *, llm: LLMClient, cache: Cache, settings: Settings) -> list[float]:
    with tracer.start_as_current_span("embed") as span:
        model = settings.embedding_model
        span.set_attribute("embedding.model", model)
        span.set_attribute("embedding.input_count", 1)
        key = make_key(model, question)
        cached = await cache.get("embedding", key)
        span.set_attribute("embedding.cache_hit", cached is not None)
        if cached is not None:
            return cached
        embedding = (await llm.embed([question], model=model))[0]
        await cache.set("embedding", key, embedding, settings.embedding_cache_ttl_s)
        return embedding


async def vector_search(
    pool: asyncpg.Pool, embedding: list[float], *, tenant_id: str, limit: int
) -> list[Chunk]:
    with tracer.start_as_current_span("retrieve") as span:
        span.set_attribute("retrieval.tenant_id", tenant_id)
        span.set_attribute("retrieval.top_k", limit)
        rows = await pool.fetch(
            """
            SELECT c.doc_id, d.title, c.content, 1 - (c.embedding <=> $1) AS similarity
            FROM chunks c
            JOIN documents d ON d.id = c.doc_id
            WHERE c.tenant_id = $2
            ORDER BY c.embedding <=> $1
            LIMIT $3
            """,
            embedding,
            tenant_id,
            limit,
        )
        chunks = [Chunk(r["doc_id"], r["title"], r["content"], float(r["similarity"])) for r in rows]
        scores = [round(chunk.similarity, 4) for chunk in chunks]
        span.set_attribute("retrieval.returned", len(chunks))
        span.set_attribute("retrieval.similarity_scores", scores)
        log.info(
            "retrieval",
            extra={
                "tenant_id": tenant_id,
                "requested": limit,
                "returned": len(chunks),
                "top_similarity": scores[0] if scores else None,
            },
        )
        return chunks


def rerank(question: str, chunks: list[Chunk], *, top_k: int, lexical_weight: float) -> list[Chunk]:
    """Blend vector similarity with keyword overlap between the question and each chunk."""
    with tracer.start_as_current_span("rerank") as span:
        span.set_attribute("rerank.input_count", len(chunks))
        span.set_attribute("rerank.top_k", top_k)
        question_words = keywords(question)
        scored = []
        for chunk in chunks:
            overlap = len(question_words & keywords(f"{chunk.title} {chunk.content}"))
            lexical = overlap / len(question_words) if question_words else 0.0
            score = (1 - lexical_weight) * chunk.similarity + lexical_weight * lexical
            scored.append(replace(chunk, score=score))
        scored.sort(key=lambda chunk: (-chunk.score, chunk.doc_id))
        top = scored[:top_k]
        span.set_attribute("rerank.scores", [round(chunk.score, 4) for chunk in top])
        return top


async def retrieve(
    question: str,
    *,
    tenant_id: str,
    top_k: int,
    pool: asyncpg.Pool,
    llm: LLMClient,
    cache: Cache,
    settings: Settings,
) -> list[Chunk]:
    embedding = await embed_query(question, llm=llm, cache=cache, settings=settings)
    limit = max(settings.retrieval_candidates, top_k)
    candidates = await vector_search(pool, embedding, tenant_id=tenant_id, limit=limit)
    return rerank(question, candidates, top_k=top_k, lexical_weight=settings.rerank_lexical_weight)

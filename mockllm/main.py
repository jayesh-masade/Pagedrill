"""Mock of an OpenAI-style API: chat completions, embeddings, fault injection."""
import asyncio
import hashlib
import json
import os
import time
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from mockllm import answering, embeddings, extraction, tokens
from mockllm.faults import FaultConfig, state

CHAT_MODELS = {"chat-small-1": 4096, "chat-large-1": 16384}  # name -> context window
RERANK_MODELS = ("rerank-small-1",)
HANG_SECONDS = 3600


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    model: str
    messages: list[ChatMessage]
    max_tokens: int | None = None
    temperature: float | None = None
    stream: bool = False
    response_format: dict[str, Any] | None = None


class EmbeddingRequest(BaseModel):
    model: str
    input: str | list[str]


class RerankRequest(BaseModel):
    model: str
    query: str
    documents: list[str]
    top_n: int | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.environ.get("MOCKLLM_PRELOAD") == "1":
        await run_in_threadpool(embeddings.preload)
    yield


app = FastAPI(title="mockllm", lifespan=lifespan)


def _error(status: int, message: str, code: str, headers: dict[str, str] | None = None) -> JSONResponse:
    kind = "rate_limit_error" if status == 429 else "invalid_request_error"
    body = {"error": {"message": message, "type": kind, "code": code}}
    return JSONResponse(body, status_code=status, headers=headers)


async def _apply_faults(kind: str, request: BaseModel) -> JSONResponse | None:
    """Run the request-level faults. Returns an error response if the request is rejected."""
    state.stats[f"{kind}.requests"] += 1
    key = hashlib.sha1(request.model_dump_json().encode()).hexdigest()[:12]  # same body, same key
    state.requests.append({"kind": kind, "model": request.model, "t": time.time(), "key": key})
    if not state.applies_to(kind):
        return None
    retry_after = state.check_rate_limit()
    if retry_after is not None:
        state.stats[f"{kind}.rate_limited"] += 1
        return _error(
            429,
            "Rate limit reached. Please retry after the indicated delay.",
            "rate_limit_exceeded",
            {"Retry-After": str(retry_after)},
        )
    if state.config.hang or state.config.hang_next > 0:
        state.config.hang_next = max(0, state.config.hang_next - 1)
        state.stats[f"{kind}.hung"] += 1
        await asyncio.sleep(HANG_SECONDS)
    if state.config.latency_ms:
        await asyncio.sleep(state.config.latency_ms / 1000)
    return None


def _complete(request: ChatRequest) -> tuple[str, str]:
    """Return (content, finish_reason)."""
    last_user = next((m.content for m in reversed(request.messages) if m.role == "user"), "")
    system = "\n".join(m.content for m in request.messages if m.role == "system")
    if request.response_format and request.response_format.get("type") in ("json_object", "json_schema"):
        omit = tuple(state.config.omit_json_keys) if state.applies_to("chat") else ()
        content = extraction.extract(last_user, keys=extraction.requested_keys(system), omit=omit)
    else:
        instructions = system + "\n" + answering.instructions_in(last_user)
        content = answering.answer(last_user, grounded=answering.told_to_admit_ignorance(instructions))

    limits = [n for n in (request.max_tokens,) if n is not None]
    if state.applies_to("chat") and state.config.truncate_tokens is not None:
        limits.append(state.config.truncate_tokens)
    if limits:
        content, truncated = tokens.truncate(content, min(limits))
        if truncated:
            return content, "length"
    return content, "stop"


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatRequest):
    rejected = await _apply_faults("chat", request)
    if rejected:
        return rejected
    if request.model not in CHAT_MODELS:
        return _error(404, f"The model `{request.model}` does not exist", "model_not_found")

    prompt_tokens = sum(tokens.count(m.content) + 4 for m in request.messages)
    if prompt_tokens > CHAT_MODELS[request.model]:
        state.stats["chat.context_exceeded"] += 1
        return _error(
            400,
            f"This model's maximum context length is {CHAT_MODELS[request.model]} tokens. "
            f"However, your messages resulted in {prompt_tokens} tokens.",
            "context_length_exceeded",
        )

    content, finish_reason = _complete(request)
    completion_tokens = tokens.count(content)
    usage = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }
    digest = hashlib.sha1(request.model_dump_json().encode()).hexdigest()[:24]
    base = {"id": f"chatcmpl-{digest}", "created": int(time.time()), "model": request.model}
    state.stats["chat.ok"] += 1

    if not request.stream:
        return {
            **base,
            "object": "chat.completion",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": finish_reason,
                }
            ],
            "usage": usage,
        }

    async def event_stream():
        chunk = {**base, "object": "chat.completion.chunk"}
        delay = state.config.stream_chunk_delay_ms / 1000
        for piece in tokens.pieces(content):
            delta = {"index": 0, "delta": {"content": piece}, "finish_reason": None}
            yield f"data: {json.dumps({**chunk, 'choices': [delta]})}\n\n"
            if delay:
                await asyncio.sleep(delay)
        final = {"index": 0, "delta": {}, "finish_reason": finish_reason}
        yield f"data: {json.dumps({**chunk, 'choices': [final], 'usage': usage})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/v1/embeddings")
async def create_embeddings(request: EmbeddingRequest):
    rejected = await _apply_faults("embeddings", request)
    if rejected:
        return rejected
    if request.model not in embeddings.MODELS:
        return _error(404, f"The model `{request.model}` does not exist", "model_not_found")

    inputs = [request.input] if isinstance(request.input, str) else request.input
    vectors = await run_in_threadpool(embeddings.embed, request.model, inputs)
    prompt_tokens = sum(tokens.count(text) for text in inputs)
    state.stats["embeddings.ok"] += 1
    return {
        "object": "list",
        "data": [{"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vectors)],
        "model": request.model,
        "usage": {"prompt_tokens": prompt_tokens, "total_tokens": prompt_tokens},
    }


@app.post("/v1/rerank")
async def rerank(request: RerankRequest):
    rejected = await _apply_faults("rerank", request)
    if rejected:
        return rejected
    if request.model not in RERANK_MODELS:
        return _error(404, f"The model `{request.model}` does not exist", "model_not_found")

    scores = [answering.relevance(request.query, document) for document in request.documents]
    order = sorted(range(len(scores)), key=lambda index: (-scores[index], index))
    state.stats["rerank.ok"] += 1
    return {
        "model": request.model,
        "results": [{"index": index, "relevance_score": scores[index]} for index in order[: request.top_n]],
        "usage": {"prompt_tokens": tokens.count(request.query) + sum(tokens.count(d) for d in request.documents)},
    }


@app.get("/v1/models")
async def list_models():
    names = [*CHAT_MODELS, *embeddings.MODELS, *RERANK_MODELS]
    return {"object": "list", "data": [{"id": name, "object": "model"} for name in names]}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/admin/faults")
async def get_faults():
    return state.config


@app.post("/admin/faults")
async def set_faults(config: FaultConfig):
    """Replace the fault configuration. Fields left out go back to their defaults."""
    state.configure(config)
    return state.config


@app.get("/admin/stats")
async def get_stats():
    return dict(state.stats)


@app.get("/admin/requests")
async def get_requests():
    """Every request received since the last reset, oldest first: kind, model, time, body key."""
    return list(state.requests)


@app.post("/admin/reset")
async def reset():
    """Clear all faults and request counters."""
    state.reset()
    return {"status": "reset"}

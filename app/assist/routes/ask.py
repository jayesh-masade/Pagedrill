import json
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from assist.llm import ChatResult, LLMError
from assist.logs import current_trace_id
from assist.rag import AskRequest, AskResponse, Services, answer_question, stream_answer
from assist.routes import get_services

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest, services: Annotated[Services, Depends(get_services)]) -> AskResponse:
    return await answer_question(request, services)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/ask/stream")
async def ask_stream(
    services: Annotated[Services, Depends(get_services)],
    question: Annotated[str, Query(min_length=1, max_length=2000)],
    tenant_id: str = "docs",
    top_k: Annotated[int | None, Query(ge=1, le=20)] = None,
    session_id: str | None = None,
) -> StreamingResponse:
    request = AskRequest(question=question, tenant_id=tenant_id, top_k=top_k, session_id=session_id)
    sources, stream = await stream_answer(request, services)
    trace_id = current_trace_id()

    async def events():
        yield _sse("sources", {"sources": [s.model_dump() for s in sources], "trace_id": trace_id})
        try:
            async for item in stream:
                if isinstance(item, ChatResult):
                    usage = {"prompt_tokens": item.prompt_tokens, "completion_tokens": item.completion_tokens}
                    yield _sse("done", {"finish_reason": item.finish_reason, "usage": usage})
                else:
                    yield _sse("token", {"text": item})
        except LLMError as exc:
            yield _sse("error", {"detail": str(exc)})

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)

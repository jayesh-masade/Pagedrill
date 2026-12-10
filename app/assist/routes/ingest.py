from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from assist.ingest import Document, ingest_documents
from assist.rag import Services
from assist.routes import get_services

router = APIRouter()


class IngestRequest(BaseModel):
    documents: list[Document] = Field(min_length=1, max_length=500)


class IngestResponse(BaseModel):
    documents: int
    chunks: int


@router.post("/ingest", response_model=IngestResponse)
async def ingest(request: IngestRequest, services: Annotated[Services, Depends(get_services)]) -> IngestResponse:
    chunks = await ingest_documents(
        request.documents,
        pool=services.pool,
        llm=services.llm,
        cache=services.cache,
        settings=services.settings,
    )
    return IngestResponse(documents=len(request.documents), chunks=chunks)

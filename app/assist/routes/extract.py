from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from assist.extract import TicketFields, extract_ticket
from assist.rag import Services
from assist.routes import get_services

router = APIRouter()


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


@router.post("/extract", response_model=TicketFields)
async def extract(request: ExtractRequest, services: Annotated[Services, Depends(get_services)]) -> TicketFields:
    return await extract_ticket(request.text, llm=services.llm, settings=services.settings)

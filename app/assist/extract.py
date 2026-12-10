"""Structured extraction of support tickets."""
import json
import logging
from typing import Literal

from pydantic import BaseModel, ValidationError

from assist.config import Settings
from assist.llm import LLMClient, LLMError
from assist.prompts import build_extract_messages

log = logging.getLogger("assist.extract")


class TicketFields(BaseModel):
    ticket_id: str | None
    customer_email: str | None
    workspace: str | None
    plan: Literal["Starter", "Team", "Scale", "Enterprise"] | None
    summary: str
    product_area: str
    error_codes: list[str]
    requested_actions: list[str]
    severity: Literal["low", "medium", "high", "critical"]


class ExtractionError(LLMError):
    """The model did not return a complete, valid extraction."""


async def extract_ticket(ticket: str, *, llm: LLMClient, settings: Settings) -> TicketFields:
    result = await llm.chat(
        build_extract_messages(ticket),
        max_tokens=settings.extract_max_tokens,
        response_format={"type": "json_object"},
    )
    if result.finish_reason != "stop":
        log.error("extract_incomplete", extra={"finish_reason": result.finish_reason})
        raise ExtractionError(f"model output incomplete (finish_reason={result.finish_reason})")
    try:
        return TicketFields.model_validate(json.loads(result.content))
    except (ValueError, ValidationError) as exc:
        log.error("extract_invalid", extra={"error": str(exc)[:300]})
        raise ExtractionError("model output was not a valid extraction") from exc

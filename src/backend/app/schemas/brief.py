"""Schemas for governed brief-mode RAG endpoints."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.rag import RagCitation


class BriefInputPayload(BaseModel):
    type: Literal["text", "json", "form", "file_upload"] = "text"
    content: str = Field(..., min_length=1)
    explicit_tier: Literal["brief", "detailed", "structured"] | None = None


class BriefTurnRequest(BaseModel):
    conversation_id: uuid.UUID | None = None
    input: BriefInputPayload


class BriefTurnResponse(BaseModel):
    project_id: uuid.UUID
    conversation_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    mapping_run_id: uuid.UUID
    mode: str
    response_text: str
    mapping: dict[str, Any]
    unresolved: list[str]
    confidence: dict[str, float]
    follow_up_questions: list[str]
    citations: list[RagCitation]
    spec_generated: bool = False
    spec_id: uuid.UUID | None = None

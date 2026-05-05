"""
Pydantic schemas for Conversation and Message CRUD.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ── Conversation ────────────────────────────────────────────────────

class ConversationCreate(BaseModel):
    """Payload for creating a conversation.
    
    conversation_no is auto-incremented by the service.
    """
    title: Optional[str] = Field(default=None, max_length=255)


class ConversationUpdate(BaseModel):
    """Payload for updating a conversation (e.g. title)."""
    title: Optional[str] = Field(default=None, max_length=255)


class ConversationRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    conversation_no: int
    title: Optional[str]
    created_at: datetime


# ── Message ─────────────────────────────────────────────────────────

class MessageCreate(BaseModel):
    """Payload for sending a message in a conversation."""
    author_id: Optional[uuid.UUID] = None
    role: str = Field(..., max_length=20)
    content: str = Field(..., min_length=1)
    message_metadata: dict[str, Any] = Field(
        default_factory=dict,
        alias="metadata",
    )


class MessageRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    author_id: Optional[uuid.UUID]
    role: str
    content: str
    message_metadata: dict[str, Any] = Field(default_factory=dict, alias="metadata")
    created_at: datetime

    @field_validator("message_metadata", mode="before")
    @classmethod
    def _ensure_dict(cls, v: Any) -> dict[str, Any]:
        """SQLAlchemy JSONB may return MetaData() wrapper instead of plain dict."""
        if v is None:
            return {}
        if isinstance(v, dict):
            return v
        # Handle SQLAlchemy MetaData / MutableDict wrappers
        return dict(v) if hasattr(v, "__iter__") else {}

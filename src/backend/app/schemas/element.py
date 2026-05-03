"""
Pydantic schemas for RoomElement CRUD.
"""
from __future__ import annotations

import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class RoomElementCreate(BaseModel):
    """Payload for creating an element within a room."""
    element_type: str = Field(..., max_length=50)
    catalog_ref: Optional[str] = Field(default=None, max_length=100)
    quantity: int = Field(default=1, ge=1)


class RoomElementUpdate(BaseModel):
    """Partial-update payload for a room element."""
    element_type: Optional[str] = Field(default=None, max_length=50)
    catalog_ref: Optional[str] = Field(default=None, max_length=100)
    quantity: Optional[int] = Field(default=None, ge=1)


class RoomElementRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    room_id: uuid.UUID
    element_type: str
    catalog_ref: Optional[str]
    quantity: int

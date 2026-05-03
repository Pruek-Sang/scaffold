"""
Pydantic schemas for Room CRUD.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class RoomCreate(BaseModel):
    """Payload for creating a room within a project."""
    floor_id: uuid.UUID
    room_code: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=255)
    room_type: str = Field(..., max_length=50)
    area_sqm: Optional[Decimal] = Field(default=None, ge=0)
    width_m: Optional[Decimal] = Field(default=None, ge=0)
    length_m: Optional[Decimal] = Field(default=None, ge=0)
    sort_order: int = Field(default=0)


class RoomUpdate(BaseModel):
    """Partial-update payload for a room."""
    room_code: Optional[str] = Field(default=None, max_length=50)
    name: Optional[str] = Field(default=None, max_length=255)
    room_type: Optional[str] = Field(default=None, max_length=50)
    area_sqm: Optional[Decimal] = Field(default=None, ge=0)
    width_m: Optional[Decimal] = Field(default=None, ge=0)
    length_m: Optional[Decimal] = Field(default=None, ge=0)
    sort_order: Optional[int] = Field(default=None)
    floor_id: Optional[uuid.UUID] = Field(default=None)


class RoomRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    floor_id: uuid.UUID
    project_id: uuid.UUID
    room_code: str
    name: str
    room_type: str
    area_sqm: Optional[Decimal]
    width_m: Optional[Decimal]
    length_m: Optional[Decimal]
    sort_order: int
    created_at: datetime
    updated_at: datetime

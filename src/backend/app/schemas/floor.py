"""
Pydantic schemas for Floor CRUD.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class FloorCreate(BaseModel):
    """Payload for creating a floor within a project."""
    floor_number: int = Field(..., ge=-100, le=500)
    name: str = Field(..., min_length=1, max_length=100)
    area_sqm: Optional[Decimal] = Field(default=None, ge=0)


class FloorUpdate(BaseModel):
    """Partial-update payload for a floor."""
    name: Optional[str] = Field(default=None, max_length=100)
    floor_number: Optional[int] = Field(default=None, ge=-100, le=500)
    area_sqm: Optional[Decimal] = Field(default=None, ge=0)


class FloorRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    floor_number: int
    name: str
    area_sqm: Optional[Decimal]
    created_at: datetime

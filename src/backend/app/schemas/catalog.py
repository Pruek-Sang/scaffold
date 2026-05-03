"""
Pydantic schemas for CatalogEntry CRUD.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class CatalogEntryCreate(BaseModel):
    """Payload for creating a catalog entry."""
    kind: str = Field(..., max_length=50)
    code: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    manufacturer: Optional[str] = Field(default=None, max_length=255)
    model: Optional[str] = Field(default=None, max_length=255)
    unit: str = Field(..., max_length=20)
    discipline: str = Field(..., max_length=50)
    data: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = Field(default=True)


class CatalogEntryUpdate(BaseModel):
    """Partial-update payload for a catalog entry."""
    name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    manufacturer: Optional[str] = Field(default=None, max_length=255)
    model: Optional[str] = Field(default=None, max_length=255)
    unit: Optional[str] = Field(default=None, max_length=20)
    discipline: Optional[str] = Field(default=None, max_length=50)
    data: Optional[dict[str, Any]] = None
    is_active: Optional[bool] = None


class CatalogEntryRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    code: str
    name: str
    description: Optional[str]
    manufacturer: Optional[str]
    model: Optional[str]
    unit: str
    discipline: str
    data: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime

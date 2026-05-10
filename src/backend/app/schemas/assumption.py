"""
Pydantic schemas for Assumption CRUD + lifecycle transitions.
==============================================================

Covers:
  - Create (assumption creation)
  - Read (API response)
  - Update (text/confidence changes — preserves status)
  - StatusChange (state machine transition request)
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class AssumptionCreate(BaseModel):
    """Payload for creating a new assumption.

    The ``status`` defaults to ``"unknown"`` at the database level.
    Clients do **not** supply a status on creation.
    """
    field_path: str = Field(..., max_length=500)
    assumption_text: str
    confidence: Optional[Decimal] = Field(None, ge=0, le=1)
    source: Optional[str] = Field(None, max_length=50)


class AssumptionRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_spec_id: uuid.UUID
    field_path: str
    assumption_text: str
    confidence: Optional[Decimal]
    source: Optional[str]
    status: str
    created_at: datetime


class AssumptionUpdate(BaseModel):
    """Payload for updating assumption text / confidence / source.

    Does **not** change status — use :class:`AssumptionStatusChange` for
    status transitions.
    """
    assumption_text: Optional[str] = None
    confidence: Optional[Decimal] = Field(None, ge=0, le=1)
    source: Optional[str] = Field(None, max_length=50)


class AssumptionStatusChange(BaseModel):
    """Payload for transitioning an assumption to a new status.

    The target status must be a valid transition from the current status
    per the assumption lifecycle state machine (see
    :mod:`app.services.spec_lifecycle`).
    """
    status: str = Field(
        ...,
        description="Target status: default, confirmed, engineer_only, signed",
    )

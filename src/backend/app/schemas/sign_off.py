"""
Pydantic schemas for SignOff (Phase 18 stub).

Provides serialisation contracts for the sign-off stub routes
nested under ``/projects/{pid}/specs/{sid}/sign-offs``.

References:
    - :class:`app.models.bim_core.SignOff` (ORM model)
    - :mod:`app.api.sign_offs` (Phase 18 stub routes)
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class SignOffCreate(BaseModel):
    """Payload for creating a new sign-off request.

    The sign-off is created in ``pending`` status. Only a Design Engineer
    may create or update sign-offs.
    """

    field_path: str = Field(..., max_length=500)
    role_at_signing: str = Field(..., max_length=50)
    notes: Optional[str] = None


class SignOffRead(BaseModel):
    """Read schema returned from the API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_spec_id: uuid.UUID
    field_path: str
    signed_by: Optional[uuid.UUID]
    role_at_signing: str
    status: str
    signed_at: Optional[datetime]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime


class SignOffUpdate(BaseModel):
    """Payload for updating a sign-off status or notes.

    Status transition is restricted: pending → approved | rejected.
    """

    status: Optional[str] = Field(
        None,
        description="Target status (pending → approved / rejected)",
    )
    notes: Optional[str] = None

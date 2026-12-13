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
from typing import Any, Literal, Optional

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


Discipline = Literal["architecture", "electrical", "sanitary", "civil"]


class EngineerSignOffRequest(BaseModel):
    """Request for discipline-level engineer sign-off."""

    design_run_id: uuid.UUID | None = None
    disciplines: list[str] = Field(..., min_length=1, max_length=4)
    license_number: str = Field(..., min_length=1, max_length=100)
    comment: str = Field(..., min_length=1, max_length=2000)


class EngineerRevokeRequest(BaseModel):
    """Request for revoking a discipline sign-off."""

    comment: str = Field(..., min_length=1, max_length=2000)


class DisciplineReviewStatus(BaseModel):
    """Per-discipline review status returned to the frontend."""

    discipline: Discipline
    status: str
    can_sign: bool
    pending_issues: list[dict[str, Any]]
    missing_export_codes: list[str]
    signoff_id: Optional[str] = None
    signed_at: Optional[str] = None
    license_number: Optional[str] = None
    comment: Optional[str] = None


class EngineerReviewResponse(BaseModel):
    """Engineer review page payload."""

    project_id: str
    project_name: str
    spec_id: str
    spec_version: int
    design_run_id: Optional[str]
    discipline_status: list[DisciplineReviewStatus]
    engineer_only_props: list[dict[str, Any]]
    signoff_history: list[dict[str, Any]]


class EngineerSignOffResponse(BaseModel):
    """Response for approve/revoke operations."""

    signed: list[dict[str, Any]] = Field(default_factory=list)
    revoked: Optional[dict[str, Any]] = None

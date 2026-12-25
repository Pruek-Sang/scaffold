"""
Pydantic schemas for ProjectSpec (versioned BIM spec).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ProjectSpecCreate(BaseModel):
    """Payload for creating a new spec version.
    
    version is auto-incremented by the service; the caller supplies the
    spec JSON content.
    """
    spec_json: dict[str, Any]
    source_type: Optional[str] = None
    source_message_id: Optional[uuid.UUID] = None
    # NOTE: created_by is NOT exposed here — the service layer always
    # sets it from the authenticated current_user.id.


class ProjectSpecRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    version: int
    status: str
    is_latest: bool
    spec_json: dict[str, Any]
    source_type: Optional[str]
    source_message_id: Optional[uuid.UUID]
    created_by: Optional[uuid.UUID]
    created_at: datetime


class ProjectSpecUpdate(BaseModel):
    """Payload for updating a spec version.

    Supports status transitions (e.g. draft → approved) and spec_json
    content updates. Engineer-only field checks are enforced in the
    service layer.
    """
    status: Optional[str] = Field(default=None, max_length=20)
    spec_json: Optional[dict[str, Any]] = Field(default=None)


class SpecReviseRequest(BaseModel):
    """Payload for revising a spec with inline LOD 200-300 edits.

    Each key in ``edits`` is a dotted path into ``spec_json``, and the
    value is the new value to set at that path.
    Example: ``{"site.plot_width_m": 14, "program.bedroom_count": 4}``
    """
    edits: dict[str, Any]


class SpecLayoutPreviewRequest(BaseModel):
    """Read-only bounded room re-layout preview request (never mutates DB or creates a run)."""

    model_config = ConfigDict(extra="forbid")

    swap: Optional[tuple[str, str]] = Field(
        default=None, description="Two room codes of the source run that exchange positions.")
    target_bedrooms: Optional[int] = Field(default=None, ge=1, le=8)
    target_bathrooms: Optional[int] = Field(default=None, ge=1, le=6)
    target_parking_count: Optional[int] = Field(default=None, ge=0, le=4)
    mirror_x: Optional[bool] = None
    source_run_id: Optional[str] = None
    request_sequence: int = Field(default=1, ge=1)


class SpecLayoutCommitRequest(SpecLayoutPreviewRequest):
    """The same request that produced the reviewed preview, plus the identity of that preview."""

    swap: tuple[str, str]
    source_run_id: str
    draft_id: uuid.UUID
    source_fingerprint: str = Field(..., pattern=r"^[0-9a-f]{64}$")


class LayoutPromotionRead(BaseModel):
    """``promoted`` means the draft is the active revision. Every other status keeps the source.

    GATE_INCOMPLETE identifies unresolved checks. A promoted pilot can carry only disclosed gaps
    that its source revision already had.
    """

    model_config = ConfigDict(from_attributes=True)

    spec_id: uuid.UUID
    source_spec_id: uuid.UUID
    design_run_id: Optional[uuid.UUID]
    status: Literal["calculating", "checking", "held", "superseded", "promoted"]
    gate_status: Optional[Literal["GATE_FAILED", "GATE_INCOMPLETE", "GATE_COMPLETE"]]
    gates: list[dict[str, Any]]
    promoted_at: Optional[datetime]


class LayoutDraftRead(BaseModel):
    """One swapped layout that is not the active design. Open it with ``design_run_id``."""

    model_config = ConfigDict(from_attributes=True)

    spec_id: uuid.UUID
    version: int
    source_spec_id: uuid.UUID
    design_run_id: Optional[uuid.UUID]
    run_status: Optional[str]
    status: Literal["calculating", "checking", "held", "superseded"]
    gate_status: Optional[Literal["GATE_FAILED", "GATE_INCOMPLETE", "GATE_COMPLETE"]]
    created_at: datetime


class SpecLayoutCommitResponse(BaseModel):
    """The draft revision of this request. The source stays active until it is promoted."""

    spec_id: uuid.UUID
    version: int
    source_spec_id: uuid.UUID
    design_run_id: Optional[uuid.UUID]
    run_status: str
    run_error: Optional[Any] = None
    promotion: LayoutPromotionRead

"""
Pydantic schemas for ProjectSpec (versioned BIM spec).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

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

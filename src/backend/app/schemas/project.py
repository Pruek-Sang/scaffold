"""
Pydantic schemas for Project CRUD.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    """Payload for creating a new project."""
    owner_id: uuid.UUID
    code: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=255)
    status: str = Field(default="draft", max_length=20)


class ProjectUpdate(BaseModel):
    """Partial-update payload for a project. All fields optional."""
    name: Optional[str] = Field(default=None, max_length=255)
    status: Optional[str] = Field(default=None, max_length=20)


class ProjectRead(BaseModel):
    """Read schema returned from the API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    code: str
    name: str
    status: str
    created_at: datetime
    updated_at: datetime


class ProjectMemberCreate(BaseModel):
    """Payload for adding a member to a project."""
    user_id: uuid.UUID
    role: str = Field(default="viewer", max_length=50)


class ProjectMemberRead(BaseModel):
    """Read schema returned from the project members API."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    role: str

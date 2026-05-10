"""Schemas for authenticated account context."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, EmailStr


class CurrentUserRead(BaseModel):
    """Current authenticated user returned by GET /api/v1/me."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    display_name: str
    is_active: bool
    is_superuser: bool
    roles: list[str]

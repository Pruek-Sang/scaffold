"""Auth Pydantic schemas — request / response models for auth endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    """Register a new user account."""

    email: EmailStr
    password: str = Field(..., min_length=8, description="Password, minimum 8 characters")
    display_name: str = Field(..., min_length=1, max_length=255)


class LoginRequest(BaseModel):
    """Authenticate with email + password, optionally with TOTP."""

    email: str
    password: str
    totp_code: Optional[str] = Field(None, pattern=r"^\d{6}$", description="6-digit TOTP code")


class TokenResponse(BaseModel):
    """Access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class RefreshResponse(BaseModel):
    """Refreshed access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class MessageResponse(BaseModel):
    """Generic message response."""

    message: str


class SessionResponse(BaseModel):
    """Active auth session summary."""

    id: uuid.UUID
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    created_at: datetime
    expires_at: datetime


class SessionListResponse(BaseModel):
    """Paginated list of active sessions."""

    items: list[SessionResponse]
    total: int

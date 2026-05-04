"""Session Management Routes — /api/v1/auth/sessions

Endpoints:
  GET     /auth/sessions              — List active sessions
  DELETE  /auth/sessions/{session_id}  — Revoke a specific session
  DELETE  /auth/sessions               — Revoke ALL sessions
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.schemas.auth import MessageResponse, SessionListResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/auth/sessions", tags=["Sessions"])


# ── Routes ──────────────────────────────────────────────────────────


@router.get("", response_model=SessionListResponse)
async def list_sessions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SessionListResponse:
    """List all active sessions for the authenticated user."""
    service = AuthService(db)
    return await service.list_sessions(current_user.id)


@router.delete("/{session_id}", response_model=MessageResponse)
async def revoke_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Revoke a specific session by ID.

    The session must belong to the authenticated user.
    """
    service = AuthService(db)
    await service.revoke_session(session_id, current_user.id)
    return {"message": "Session revoked"}


@router.delete("", response_model=MessageResponse)
async def revoke_all_sessions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Revoke all active sessions for the authenticated user."""
    service = AuthService(db)
    count = await service.revoke_all_sessions(current_user.id)
    return {"message": f"{count} session(s) revoked"}

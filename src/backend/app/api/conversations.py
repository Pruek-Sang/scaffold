"""
Conversation + Message Routes
==============================
  POST   /api/v1/projects/{project_id}/conversations
  GET    /api/v1/projects/{project_id}/conversations
  POST   /api/v1/conversations/{conv_id}/messages
  GET    /api/v1/conversations/{conv_id}/messages

Business rules:
  - conversation_no auto-increments per project
  - Messages are created within an existing conversation
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Conversation, Message, Project
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.conversation import (
    ConversationCreate,
    ConversationRead,
    ConversationUpdate,
    MessageCreate,
    MessageRead,
)
from app.schemas.filters import ConversationFilterParams, ConversationSortParams
from app.auth.dependencies import require_role

router = APIRouter(tags=["Conversations"])


# ── Helpers ─────────────────────────────────────────────────────────

async def _verify_project_exists(
    project_id: uuid.UUID, db: AsyncSession
) -> None:
    stmt = select(Project).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


async def _verify_conversation_exists(
    conv_id: uuid.UUID, db: AsyncSession
) -> Conversation:
    stmt = select(Conversation).where(Conversation.id == conv_id)
    result = await db.execute(stmt)
    conv = result.scalars().first()
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    return conv


async def _get_next_conversation_no(
    project_id: uuid.UUID, db: AsyncSession
) -> int:
    """Return the next conversation_no for a project (raw query)."""
    stmt = (
        select(func.coalesce(func.max(Conversation.conversation_no), 0))
        .where(Conversation.project_id == project_id)
    )
    result = await db.execute(stmt)
    max_no: int = result.scalar_one()
    return max_no + 1


# ── Conversation Routes ────────────────────────────────────────────

@router.post(
    "/projects/{project_id}/conversations",
    response_model=ConversationRead,
    status_code=201,
)
async def create_conversation(
    project_id: uuid.UUID,
    payload: ConversationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Conversation:
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(Conversation, db)
    # Retry loop: allocate conversation_no → INSERT; on IntegrityError,
    # rollback and retry once with a fresh number.
    for _attempt in range(2):
        conversation_no = await _get_next_conversation_no(project_id, db)
        try:
            return await repo.create(
                project_id=project_id,
                conversation_no=conversation_no,
                **payload.model_dump(),
            )
        except IntegrityError:
            await db.rollback()
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Could not allocate conversation number — please retry",
    )


@router.get(
    "/projects/{project_id}/conversations",
    response_model=PaginatedResponse[ConversationRead],
)
async def list_conversations(
    project_id: uuid.UUID,
    filters: ConversationFilterParams = Depends(),
    sort: ConversationSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ConversationRead]:
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(Conversation, db)
    # Include project_id filter in addition to any query-param filters
    filter_dict = filters.model_dump(exclude_none=True)
    filter_dict["project_id"] = str(project_id)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters=filter_dict,
        sort_by=sort.sort_by,
        order=sort.order,
    )
    return PaginatedResponse(
        items=items, total=total,  # type: ignore[arg-type]
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get(
    "/projects/{project_id}/conversations/{conv_id}",
    response_model=ConversationRead,
)
async def get_conversation(
    project_id: uuid.UUID,
    conv_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Conversation:
    await _verify_project_exists(project_id, db)
    conv = await _verify_conversation_exists(conv_id, db)
    if conv.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found in this project",
        )
    return conv


@router.patch(
    "/projects/{project_id}/conversations/{conv_id}",
    response_model=ConversationRead,
)
async def update_conversation(
    project_id: uuid.UUID,
    conv_id: uuid.UUID,
    payload: ConversationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Conversation:
    await _verify_project_exists(project_id, db)
    conv = await _verify_conversation_exists(conv_id, db)
    if conv.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found in this project",
        )
    repo = BaseRepository(Conversation, db)
    data = payload.model_dump(exclude_unset=True)
    return await repo.update(conv, **data)


@router.delete(
    "/projects/{project_id}/conversations/{conv_id}",
    status_code=204,
)
async def delete_conversation(
    project_id: uuid.UUID,
    conv_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> None:
    await _verify_project_exists(project_id, db)
    conv = await _verify_conversation_exists(conv_id, db)
    if conv.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found in this project",
        )
    repo = BaseRepository(Conversation, db)
    await repo.delete(conv)


# ── Message Routes ─────────────────────────────────────────────────

@router.post(
    "/conversations/{conv_id}/messages",
    response_model=MessageRead,
    status_code=201,
)
async def send_message(
    conv_id: uuid.UUID,
    payload: MessageCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Message:
    await _verify_conversation_exists(conv_id, db)
    repo = BaseRepository(Message, db)
    return await repo.create(
        conversation_id=conv_id,
        **payload.model_dump(by_alias=True),
    )


@router.get(
    "/conversations/{conv_id}/messages",
    response_model=PaginatedResponse[MessageRead],
)
async def list_messages(
    conv_id: uuid.UUID,
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[MessageRead]:
    await _verify_conversation_exists(conv_id, db)

    count_stmt = (
        select(func.count())
        .select_from(Message)
        .where(Message.conversation_id == conv_id)
    )
    count_result = await db.execute(count_stmt)
    total: int = count_result.scalar_one()

    stmt = (
        select(Message)
        .where(Message.conversation_id == conv_id)
        .order_by(Message.created_at.asc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    result = await db.execute(stmt)
    items = result.scalars().all()

    return PaginatedResponse(
        items=[MessageRead.model_validate(item, from_attributes=True) for item in items],
        total=total,
        offset=pagination.offset, limit=pagination.limit,
    )

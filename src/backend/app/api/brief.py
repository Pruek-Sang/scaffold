"""Governed brief-mode endpoint with RAG citations."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import BriefMappingRun, Conversation, Message, Project
from app.schemas.brief import BriefTurnRequest, BriefTurnResponse
from app.schemas.rag import RagCitation
from app.services.ai_governance import AIGovernanceService
from app.services.rag import RagService
from src.ai.rag.brief_contract import map_brief_text

router = APIRouter(prefix="/brief", tags=["Brief"])


@router.post("/projects/{project_id}/turns", response_model=BriefTurnResponse, status_code=201)
async def create_brief_turn(
    project_id: uuid.UUID,
    payload: BriefTurnRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> BriefTurnResponse:
    await _verify_project(project_id, db)

    governance = await AIGovernanceService(db).evaluate_request(
        current_user,
        request_path=f"/api/v1/brief/projects/{project_id}/turns",
        request_method="POST",
        request_kind="brief_mapping",
        project_id=project_id,
        metadata={
            "input_type": payload.input.type,
            "explicit_tier": payload.input.explicit_tier,
        },
        prompt_tokens=max(1, len(payload.input.content) // 4),
    )
    if not governance.allowed:
        raise HTTPException(
            status_code=governance.status_code,
            detail=governance.block_reason or "AI request blocked",
        )

    conversation = await _get_or_create_conversation(project_id, payload.conversation_id, db)
    user_message = Message(
        conversation_id=conversation.id,
        author_id=current_user.id,
        role="user",
        content=payload.input.content,
        message_metadata={"input_type": payload.input.type, "source": "brief_mode"},
    )
    db.add(user_message)
    await db.flush()

    mapping = map_brief_text(
        payload.input.content,
        explicit_tier=payload.input.explicit_tier,
        input_type=payload.input.type,
    )
    rag_result = await RagService(db).search(
        payload.input.content,
        top_k=5,
        intent="brief_mapping",
        project_id=project_id,
        user_id=current_user.id,
        embedding_mode="none",
    )
    response_text = _compose_response_text(mapping.follow_up_questions, len(rag_result.hits))

    mapping_run = BriefMappingRun(
        project_id=project_id,
        source_message_id=user_message.id,
        mapping_json=mapping.mapping,
        unresolved_json=mapping.unresolved,
        confidence_json=mapping.confidence,
        status="draft",
        created_by=current_user.id,
    )
    db.add(mapping_run)
    await db.flush()

    assistant_message = Message(
        conversation_id=conversation.id,
        author_id=None,
        role="assistant",
        content=response_text,
        message_metadata={
            "source": "brief_mode_rag",
            "mapping_run_id": str(mapping_run.id),
            "citations": [
                {
                    "chunk_id": str(hit.chunk_id),
                    "source_path": hit.source_path,
                    "score": hit.score,
                }
                for hit in rag_result.hits
            ],
        },
    )
    db.add(assistant_message)
    await db.commit()
    await db.refresh(assistant_message)

    return BriefTurnResponse(
        project_id=project_id,
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
        mapping_run_id=mapping_run.id,
        mode=mapping.mode,
        response_text=response_text,
        mapping=mapping.mapping,
        unresolved=mapping.unresolved,
        confidence=mapping.confidence,
        follow_up_questions=mapping.follow_up_questions,
        citations=[_citation_from_hit(hit) for hit in rag_result.hits],
    )


async def _verify_project(project_id: uuid.UUID, db: AsyncSession) -> None:
    result = await db.execute(select(Project.id).where(Project.id == project_id))
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")


async def _get_or_create_conversation(
    project_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    db: AsyncSession,
) -> Conversation:
    if conversation_id is not None:
        result = await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.project_id == project_id,
            )
        )
        conversation = result.scalars().first()
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
        return conversation

    max_result = await db.execute(
        select(func.coalesce(func.max(Conversation.conversation_no), 0)).where(
            Conversation.project_id == project_id
        )
    )
    conversation = Conversation(
        project_id=project_id,
        conversation_no=int(max_result.scalar_one()) + 1,
        title="Brief mode",
    )
    db.add(conversation)
    await db.flush()
    return conversation


def _compose_response_text(follow_up_questions: list[str], citation_count: int) -> str:
    if follow_up_questions:
        question_text = "\n".join(f"- {question}" for question in follow_up_questions)
        return (
            "ระบบตีความ brief และดึง knowledge ที่เกี่ยวข้องแล้วค่ะ "
            f"มี citation {citation_count} รายการเพื่อใช้ตรวจเหตุผลประกอบ\n"
            f"{question_text}"
        )
    return (
        "ระบบตีความ brief และดึง knowledge ที่เกี่ยวข้องแล้วค่ะ "
        f"มี citation {citation_count} รายการ พร้อมเข้าสู่ขั้น confirm mapping"
    )


def _citation_from_hit(hit: object) -> RagCitation:
    return RagCitation(
        chunk_id=hit.chunk_id,
        chunk_key=hit.chunk_key,
        source_key=hit.source_key,
        source_path=hit.source_path,
        title=hit.title,
        source_type=hit.source_type,
        discipline=hit.discipline,
        score=hit.score,
        metadata=hit.metadata,
    )

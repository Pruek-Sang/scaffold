"""Read and record the values that the owner, a surveyor or an engineer must give for one Spec version."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Floor, Project, ProjectSpec, Room
from app.schemas.spec import ProjectSpecRead
from app.security.project_access import AccessPolicy, require_project_access
from app.services import professional_inputs as inputs
from app.services.spec_service import SpecService

router = APIRouter(prefix="/projects/{project_id}/specs/{spec_id}/professional-inputs", tags=["Professional inputs"])


class ProfessionalInputsWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    records: list[dict[str, Any]]


async def _rooms(db: AsyncSession, project_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = await db.execute(select(Floor.floor_number, Room.room_code, Room.name, Room.room_type).join(
        Floor, Room.floor_id == Floor.id).where(Room.project_id == project_id).order_by(Floor.floor_number, Room.room_code))
    return [{"floor_number": row[0], "room_code": row[1], "name": row[2], "room_type": row[3]} for row in rows]


@router.get("")
async def read_professional_inputs(
    spec_id: uuid.UUID,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    spec = await db.scalar(select(ProjectSpec).where(ProjectSpec.id == spec_id, ProjectSpec.project_id == project.id))
    if spec is None:
        raise HTTPException(status_code=404, detail="Spec version not found in this project")
    return {"spec_id": str(spec.id), "version": spec.version, "is_latest": spec.is_latest, "bases": inputs.BASES,
            "groups": inputs.overview((spec.spec_json or {}).get(inputs.SPEC_KEY)), "rooms": await _rooms(db, project.id)}


@router.post("", response_model=ProjectSpecRead)
async def record_professional_inputs(
    spec_id: uuid.UUID,
    payload: ProfessionalInputsWrite,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> ProjectSpec:
    """Save the whole register as a new Spec version. The earlier version and its Runs keep their own values."""
    try:
        register = inputs.checked({"records": payload.records})
    except inputs.InputError as error:
        raise HTTPException(status_code=422, detail=error.detail) from error
    places = {(row["floor_number"], row["room_code"]) for row in await _rooms(db, project.id)}
    for index, record in enumerate(register["records"]):
        target = record["target"]
        if "room_code" in target and (target["floor_number"], target["room_code"]) not in places:
            raise HTTPException(status_code=422, detail=inputs.InputError(
                "ไม่พบห้องนี้ในรุ่นปัจจุบัน", f"{inputs.SPEC_KEY}.records.{index}.target").detail)
    return await SpecService(db).revise_spec(
        project_id=project.id, spec_id=spec_id, edits={inputs.SPEC_KEY: register}, current_user=current_user)

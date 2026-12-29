"""Read schemas for the project command surface."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.export_store import sanitize_public_export_metadata


class ValidationResultRead(BaseModel):
    """Validation result summary for a project."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    design_run_id: uuid.UUID
    project_id: uuid.UUID
    validation_rule_id: uuid.UUID
    result: str
    source_table: str
    source_id: uuid.UUID
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ExportRead(BaseModel):
    """Generated export summary for a project."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    project_id: uuid.UUID
    design_run_id: uuid.UUID
    format: str
    file_path: str
    file_size_bytes: int | None = None
    export_metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias="export_metadata",
        serialization_alias="metadata",
    )
    exported_at: datetime

    @field_validator("export_metadata", mode="before")
    @classmethod
    def _strip_internal_storage(cls, value: Any) -> dict[str, Any]:
        return sanitize_public_export_metadata(value)


class ReviewTaskRead(BaseModel):
    """Review or approval queue item for a project."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    project_id: uuid.UUID
    project_spec_id: uuid.UUID | None = None
    design_run_id: uuid.UUID | None = None
    task_type: str
    status: str
    priority: str
    title: str
    description: str | None = None
    assigned_role: str | None = None
    assigned_to: uuid.UUID | None = None
    created_by: uuid.UUID | None = None
    due_at: datetime | None = None
    resolved_at: datetime | None = None
    resolution: dict[str, Any] | None = None
    task_metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias="task_metadata",
        serialization_alias="metadata",
    )
    created_at: datetime
    updated_at: datetime

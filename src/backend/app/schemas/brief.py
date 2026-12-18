"""Schemas for governed brief-mode RAG endpoints."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.rag import RagCitation


class BriefInputPayload(BaseModel):
    type: Literal["text", "json", "form", "file_upload"] = "text"
    content: str = Field(..., min_length=1)
    explicit_tier: Literal["brief", "detailed", "structured"] | None = None


class HouseReference(BaseModel, extra="forbid", strict=True):
    archetype_id: str = Field(max_length=64)
    catalog_version: str = Field(max_length=24)
    selected_view_id: str | None = Field(default=None, max_length=16)


class PilotLayoutRequest(HouseReference):
    """Explicit one-turn acceptance of a measured, preliminary floor plan."""

    area_policy: Literal["measured_preliminary"]
    mirror_x: bool = False
    footprint_width_m: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    footprint_depth_m: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    # A separately requested study never alters the catalog's accepted envelope.
    frame_study: Literal["facade-1217-v1", "fixed-frame-1217-v1"] | None = None


class CardEdits(BaseModel, extra="forbid"):
    fields: dict[str, Any] = Field(default_factory=dict, max_length=64)
    resolved: list[str] = Field(default_factory=list, max_length=64)


class ConfigurationPreview(CardEdits):
    content: str = Field(default="", max_length=12000)
    conversation_id: uuid.UUID | None = None
    reference: HouseReference | None = None


class BriefTurnRequest(BaseModel):
    pilot_layout: PilotLayoutRequest | None = None
    configuration: CardEdits | None = None
    reference: HouseReference | None = None
    previous_assistant_id: uuid.UUID | None = None
    preliminary: bool = False
    conversation_id: uuid.UUID | None = None
    input: BriefInputPayload


def _strip_none(value: Any) -> Any:
    """Recursively replace None/null with explicit sentinel in mapping dicts.

    Guarantees no JSON null reaches the frontend.  Unresolved fields are
    represented as ``{"_missing": True}`` so the UI can distinguish
    "never extracted" from "explicitly zero".
    """
    _MISSING: dict[str, Any] = {"_missing": True}

    def _walk(v: Any) -> Any:
        if v is None:
            return _MISSING
        if isinstance(v, dict):
            return {k: _walk(val) for k, val in v.items()}
        if isinstance(v, list):
            return [_walk(item) for item in v]
        return v

    return _walk(value)


class BriefRegionReference(BaseModel):
    bearing_kpa: float
    pile: bool
    material_factor: float
    labor_factor: float


class BriefDraftReference(BaseModel):
    edition: str
    regions: dict[str, BriefRegionReference]
    voltage_ln: float
    voltage_ll: float
    power_factor: float
    branch_conductor_count_1ph: int
    branch_conductor_count_3ph: int


class BriefTurnResponse(BaseModel):
    draft_reference: BriefDraftReference | None = None
    project_id: uuid.UUID
    conversation_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    mapping_run_id: uuid.UUID
    mode: str
    response_text: str
    mapping: dict[str, Any]
    unresolved: list[str]
    confidence: dict[str, float]
    follow_up_questions: list[str]
    follow_up_choices: dict[str, list[str]] = Field(default_factory=dict)
    citations: list[RagCitation]
    spec_generated: bool = False
    layout_pending: bool = False
    spec_id: uuid.UUID | None = None
    source_status: dict[
        str, Literal["verified", "inferred", "needs_data", "preliminary"]
    ] = Field(default_factory=dict)

    @field_validator("mapping")
    @classmethod
    def ensure_no_nulls(cls, v: dict[str, Any]) -> dict[str, Any]:
        """Replace None values in mapping with explicit sentinel before serialization."""
        result = _strip_none(v)
        if not isinstance(result, dict):
            msg = "mapping must be a dict after null sanitization"
            raise ValueError(msg)
        return result

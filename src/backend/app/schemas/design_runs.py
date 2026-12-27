"""
Pydantic schemas for Design Runs API.
========================================
Request/Response models for design run lifecycle — create, list, get,
calc results, and BOQ retrieval.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CreateDesignRunRequest(BaseModel):
    """Payload for creating a new design run."""

    request_id: uuid.UUID | None = Field(
        default=None, description="Stable intent per actor, project, spec and options. Reuse after a lost response."
    )
    region_code: Literal["central_bkk", "north", "northeast", "east", "west", "south"] | None = None
    panel_profile: Literal["thai_standard_plugon", "full_rcbo_din_rail", "three_phase_load_center"] | None = None
    spec_id: uuid.UUID = Field(
        ..., description="ProjectSpec version to use for this run"
    )
    price_book_id: uuid.UUID | None = Field(
        default=None, description="Price book to use for BOQ pricing"
    )


class DesignRunResponse(BaseModel):
    """Read schema returned from the API for a single design run."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    spec_id: uuid.UUID | None = None
    price_book_id: uuid.UUID | None = None
    status: str
    input_snapshot: dict[str, Any]
    result_summary: dict[str, Any] | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None


class DesignRunListResponse(BaseModel):
    """Paginated list of design runs."""

    runs: list[DesignRunResponse]
    total: int


class RunHistoryEntry(BaseModel):
    """A small revision index. No project inputs or calculation snapshots."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    spec_id: uuid.UUID
    version: int
    status: str
    created_at: datetime
    draft_status: str | None
    is_current: bool


class RunHistoryPage(BaseModel):
    project_id: uuid.UUID
    runs: list[RunHistoryEntry]
    has_more: bool


class CalcResultResponse(BaseModel):
    """Read schema for a single calculation result."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    discipline: str
    calculator_name: str
    output_data: dict[str, Any]
    warnings: list[Any]
    duration_ms: int | None = None
    created_at: datetime | None = None


class BOQItemResponse(BaseModel):
    """Read schema for a single BOQ item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    discipline: str
    section: str | None = None
    description: str
    quantity: float
    unit: str
    unit_price_thb: float
    total_price_thb: float
    price_snapshot: dict[str, Any]
    created_at: datetime | None = None


class BOQSummaryResponse(BaseModel):
    """BOQ summary with per-discipline totals and grand total."""

    items: list[BOQItemResponse]
    grand_total_thb: float
    discipline_totals: dict[str, float]
    item_count: int
    review: dict[str, Any] | None = None
    provisional_estimate: dict[str, Any] | None = None

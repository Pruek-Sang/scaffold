"""
Pydantic schemas for Canvas 2D data transfer.
===============================================
DTOs for floor layouts and room geometry consumed by the Konva.js frontend.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class RoomLayoutDTO(BaseModel):
    """A single positioned room on the canvas."""

    model_config = ConfigDict(from_attributes=True)

    room_id: uuid.UUID = Field(..., description="Room UUID")
    name: str = Field(..., description="Room display name")
    x: float = Field(..., description="X position in meters from origin")
    y: float = Field(..., description="Y position in meters from origin")
    width: float = Field(..., description="Width in meters")
    length: float = Field(..., description="Length in meters")
    area_m2: float = Field(..., description="Calculated area in m²")
    room_type: str = Field(..., description="Room type classification")


class FloorLayoutDTO(BaseModel):
    """A floor containing positioned rooms."""

    model_config = ConfigDict(from_attributes=True)

    floor_id: uuid.UUID = Field(..., description="Floor UUID")
    floor_name: str = Field(..., description="Floor display name")
    floor_number: int = Field(..., description="Floor number (1-based)")
    rooms: list[RoomLayoutDTO] = Field(
        default_factory=list, description="Positioned rooms on this floor"
    )
    total_width: float = Field(
        ..., description="Total floor width in meters (bounding box)"
    )
    total_length: float = Field(
        ..., description="Total floor length in meters (bounding box)"
    )
    layout_variant: str = Field(
        default="area_rows", description="Deterministic room arrangement variant"
    )
    layout_source_status: str = Field(
        default="derived_preliminary",
        description="Whether positions came from persisted geometry or a fallback",
    )


class FloorLayoutListDTO(BaseModel):
    """List of floor layouts for a project."""

    model_config = ConfigDict(from_attributes=True)

    floors: list[FloorLayoutDTO] = Field(
        default_factory=list, description="Floor layouts"
    )


class CanvasDataDTO(BaseModel):
    """Full canvas data response for the frontend."""

    model_config = ConfigDict(from_attributes=True)

    project_id: uuid.UUID = Field(..., description="Project UUID")
    project_name: str = Field(..., description="Project display name")
    floors: list[FloorLayoutDTO] = Field(
        default_factory=list, description="Floor layouts"
    )
    spec_version: int = Field(..., description="Spec version used for this data")
    run_id: uuid.UUID | None = Field(
        default=None, description="Design run UUID (if from a specific run)"
    )

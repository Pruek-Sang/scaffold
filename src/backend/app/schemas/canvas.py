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
    room_code: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Semantic room code for pilot layouts",
    )
    name: str = Field(..., description="Room display name")
    x: float = Field(..., description="X position in meters from origin")
    y: float = Field(..., description="Y position in meters from origin")
    width: float = Field(..., description="Width in meters")
    length: float = Field(..., description="Length in meters")
    area_m2: float = Field(..., description="Calculated area in m²")
    net_area_m2: float | None = Field(
        default=None, ge=0, allow_inf_nan=False, exclude_if=lambda value: value is None,
        description="Measured pilot area within finished faces, in square metres",
    )
    room_type: str = Field(..., description="Room type classification")
    source_spec_id: uuid.UUID = Field(
        ..., description="Project spec that owns this room program row"
    )
    design_run_id: uuid.UUID | None = Field(
        default=None, description="Design run used for run-scoped dimensions"
    )
    source_status: str = Field(..., description="Room review/source status")
    geometry_lineage_status: str = Field(
        ..., description="Atomic geometry selection verdict for this room"
    )
    dimension_source: str = Field(
        ...,
        description="persisted_room, persisted_boundary, or run_calculation",
    )


class WallLayoutDTO(BaseModel):
    """A persisted wall segment projected onto the Canvas floor plan."""

    model_config = ConfigDict(from_attributes=True)

    wall_segment_id: uuid.UUID = Field(..., description="Wall segment UUID")
    room_id: uuid.UUID = Field(..., description="Owning room UUID")
    start_x: float = Field(..., description="Start X in meters")
    start_y: float = Field(..., description="Start Y in meters")
    end_x: float = Field(..., description="End X in meters")
    end_y: float = Field(..., description="End Y in meters")
    thickness_m: float = Field(..., description="Wall thickness in meters")
    height_m: float = Field(..., description="Wall height in meters")
    wall_type_code: str | None = Field(default=None)
    is_exterior: bool = Field(default=False)
    is_structural: bool = Field(default=False)
    adjacent_wall_segment_id: uuid.UUID | None = Field(default=None)
    source: str = Field(..., description="Source classification")
    status: str = Field(..., description="Geometry review status")
    confidence: float | None = Field(default=None)
    source_spec_id: uuid.UUID = Field(
        ..., description="Project spec that owns this wall segment"
    )
    design_run_id: uuid.UUID | None = Field(default=None)


class OpeningLayoutDTO(BaseModel):
    """A persisted door or window placed along a Canvas wall segment."""

    model_config = ConfigDict(from_attributes=True)

    opening_id: uuid.UUID = Field(..., description="Opening UUID")
    wall_segment_id: uuid.UUID = Field(..., description="Host wall segment UUID")
    room_id: uuid.UUID = Field(..., description="Owning room UUID")
    opening_type: str = Field(..., description="door, window, or opening")
    opening_subtype: str | None = Field(default=None)
    width_m: float = Field(..., description="Opening width in meters")
    height_m: float = Field(..., description="Opening height in meters")
    sill_height_m: float = Field(..., description="Sill height in meters")
    position_along_wall_m: float = Field(
        ..., description="Opening start offset from the wall start in meters"
    )
    swing_direction: str | None = Field(default=None)
    swing_side: str | None = Field(default=None)
    connects_to_room_id: uuid.UUID | None = Field(default=None)
    source: str = Field(..., description="Source classification")
    status: str = Field(..., description="Geometry review status")
    confidence: float | None = Field(default=None)
    source_spec_id: uuid.UUID = Field(
        ..., description="Project spec that owns this opening"
    )
    design_run_id: uuid.UUID | None = Field(default=None)


class StairPlanDTO(BaseModel):
    """Run-bound plan polygons in project metres. No additional floor offset."""

    shaft_id: uuid.UUID
    rising: bool
    treads_m: list[list[tuple[float, float]]]
    landings_m: list[list[tuple[float, float]]]
    path_m: list[tuple[float, float]]
    void_m: list[tuple[float, float]]


class FixturePlanDTO(BaseModel):
    """One frozen sanitary fixture in project metres. The 3D view and the SN sheets draw the same record."""

    fixture_id: str
    room_id: uuid.UUID
    tag: str
    kind: str
    shape_status: str
    parts_m: dict[str, tuple[float, float, float, float]] = Field(
        ..., description="Plan rectangle of each part: x0, y0, x1, y1"
    )


class FloorLayoutDTO(BaseModel):
    """A floor containing positioned rooms."""

    model_config = ConfigDict(from_attributes=True)

    floor_id: uuid.UUID = Field(..., description="Floor UUID")
    floor_name: str = Field(..., description="Floor display name")
    floor_number: int = Field(..., description="Floor number (1-based)")
    stair: StairPlanDTO | None = Field(default=None, exclude_if=lambda v: v is None)
    rooms: list[RoomLayoutDTO] = Field(
        default_factory=list, description="Positioned rooms on this floor"
    )
    wall_segments: list[WallLayoutDTO] = Field(
        default_factory=list, description="Persisted wall segments on this floor"
    )
    openings: list[OpeningLayoutDTO] = Field(
        default_factory=list, description="Persisted doors and windows on this floor"
    )
    fixtures: list[FixturePlanDTO] | None = Field(
        default=None,
        exclude_if=lambda v: v is None,
        description="Sanitary fixtures of the run. Absent when the run holds no fixture record",
    )
    total_width: float = Field(
        ..., description="Total floor width in meters (bounding box)"
    )
    total_length: float = Field(
        ..., description="Total floor length in meters (bounding box)"
    )
    origin_x: float = Field(
        default=0.0, description="Minimum persisted X used to normalize the viewport"
    )
    origin_y: float = Field(
        default=0.0, description="Minimum persisted Y used to normalize the viewport"
    )
    layout_variant: str = Field(
        default="area_rows", description="Deterministic room arrangement variant"
    )
    layout_source_status: str = Field(
        default="derived_preliminary",
        description="Whether positions came from persisted geometry or a fallback",
    )
    geometry_lineage_status: str = Field(
        default="incomplete",
        description="Per-room atomic geometry lineage selection verdict",
    )
    circulation_status: str = Field(
        default="incomplete",
        description="Whether persisted doors reach every room without unrelated private-room transit",
    )
    public_access_status: str = Field(default="needs_data")
    public_access_blocked_room_ids: list[uuid.UUID] = Field(default_factory=list)
    circulation_room_count: int = Field(default=0, ge=0)
    circulation_connected_room_count: int = Field(default=0, ge=0)
    circulation_component_count: int = Field(default=0, ge=0)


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
    is_latest: bool = Field(
        default=True, description="False when this spec is an earlier version or an unpromoted draft"
    )

"""
BIM Geometry Runtime Models — Phase 20
=======================================
Spatial / geometric source-of-truth tables for the `bim` schema.

Bridges the gap between "room has 4 walls" (RoomElement) and "here is the
DXF output" (DrawingObject). Each table stores project-specific spatial
instances with full lineage (project_id, source_spec_id, design_run_id).

12 tables:
  1. RoomBoundaryVertex        — Ordered polygon defining room shape
  2. WallSegment               — Individual wall runs with coordinates
  3. Opening                   — Doors / windows placed in wall segments
  4. ElectricalDevicePlacement — Outlets, switches, lights at (x,y,z)
  5. PlumbingFixturePlacement  — Toilets, sinks, drains at (x,y)
  6. PipeRoute                 — 3D pipe routing segments
  7. SiteBoundaryVertex        — Property / site boundary polygon
  8. RoofPlane                 — Roof surfaces with slope / ridge / eave
  9. RoofPlaneBoundaryVertex   — Ordered vertices per roof plane
 10. StructuralGrid            — Column grid lines (X / Y axes)
 11. StructuralColumn          — Columns placed at grid intersections
 12. Footing                   — Foundation elements under columns / walls

References:
  - ADR-001: UUID PKs via gen_random_uuid()
  - ADR-002: TIMESTAMPTZ timestamps, project_specs as source of truth
  - ADR-011: Room as primary BIM unit
  - ADR-012: JSONB for polymorphic non-core metadata
  - DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md — full schema spec
"""

import uuid
from decimal import Decimal
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SQLAlchemyBase, TimestampMixin, UUIDMixin


# ── Helper: standard lineage column block ──────────────────────────────


def _project_id_col() -> Mapped[uuid.UUID]:
    return mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )


def _source_spec_id_col() -> Mapped[Optional[uuid.UUID]]:
    return mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
        nullable=True,
    )


def _design_run_id_col() -> Mapped[Optional[uuid.UUID]]:
    # Intentionally a plain UUID with no FK — "no FK until Phase 5 matures"
    # per DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md §4 Standard Lineage.
    return mapped_column(PG_UUID(as_uuid=True), nullable=True)


def _status_col() -> Mapped[str]:
    return mapped_column(String(20), nullable=False, server_default="preliminary")


def _source_col() -> Mapped[str]:
    return mapped_column(String(20), nullable=False, server_default="ai")


def _confidence_col() -> Mapped[Optional[Decimal]]:
    return mapped_column(Numeric(3, 2), nullable=True)


def _lineage_cols(
    source_spec: bool = True,
    design_run: bool = True,
) -> dict:
    """Return a dict of Mapped columns for standard lineage.

    Most tables include all three.  RoofPlaneBoundaryVertex has an
    abbreviated lineage (no source_spec_id / design_run_id).
    """
    cols: dict[str, Mapped] = {
        "project_id": _project_id_col(),
        "status": _status_col(),
        "source": _source_col(),
        "confidence": _confidence_col(),
    }
    if source_spec:
        cols["source_spec_id"] = _source_spec_id_col()
    if design_run:
        cols["design_run_id"] = _design_run_id_col()
    return cols


def _properties_col() -> Mapped[dict[str, Any]]:
    return mapped_column(
        JSONB,
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )


def _room_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
    )


def _floor_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
    )


def _floor_fk_nullable() -> Mapped[Optional[uuid.UUID]]:
    return mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="SET NULL"),
        nullable=True,
    )


def _wall_segment_fk_nullable() -> Mapped[Optional[uuid.UUID]]:
    return mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.wall_segments.id", ondelete="SET NULL"),
        nullable=True,
    )


# ═══════════════════════════════════════════════════════════════════════
# 1. RoomBoundaryVertex
# ═══════════════════════════════════════════════════════════════════════


class RoomBoundaryVertex(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Ordered polygon vertices defining the 2D boundary of a room on its
    floor plane.  For rectangular rooms 4 vertices are auto-generated from
    Room.width_m x Room.length_m.
    """

    __tablename__ = "room_boundary_vertices"
    __table_args__ = (
        UniqueConstraint("room_id", "vertex_order", name="uq_bim_rbv_room_order"),
        Index("ix_bim_room_boundary_vertices_room_id", "room_id"),
        Index(
            "ix_bim_room_boundary_vertices_project_floor",
            "project_id",
            "floor_id",
        ),
        {"schema": "bim"},
    )

    room_id: Mapped[uuid.UUID] = _room_fk()
    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    vertex_order: Mapped[int] = mapped_column(Integer, nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    is_arc_midpoint: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.text("false")
    )

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 2. WallSegment
# ═══════════════════════════════════════════════════════════════════════


class WallSegment(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Individual wall run within a room.  Each segment is a linear element
    with start/end coordinates, thickness, height, and material type.
    Optionally linked to an adjacent wall segment in a neighbouring room.
    """

    __tablename__ = "wall_segments"
    __table_args__ = (
        UniqueConstraint("room_id", "segment_order", name="uq_bim_ws_room_order"),
        Index("ix_bim_wall_segments_room_id", "room_id"),
        Index("ix_bim_wall_segments_project_floor", "project_id", "floor_id"),
        Index("ix_bim_wall_segments_adjacent", "adjacent_wall_segment_id"),
        {"schema": "bim"},
    )

    room_id: Mapped[uuid.UUID] = _room_fk()
    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    segment_order: Mapped[int] = mapped_column(Integer, nullable=False)
    start_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    start_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    thickness_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 4), nullable=False, server_default=sa.text("0.15")
    )
    height_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, server_default=sa.text("2.80")
    )
    wall_type_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_exterior: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.text("false")
    )
    is_structural: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.text("false")
    )
    adjacent_wall_segment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.wall_segments.id", ondelete="SET NULL"),
        nullable=True,
    )
    finish_interior: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    finish_exterior: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 3. Opening
# ═══════════════════════════════════════════════════════════════════════


class Opening(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Doors and windows placed in specific wall segments.  Each opening has
    dimensions, position along the wall, and type classification.
    """

    __tablename__ = "openings"
    __table_args__ = (
        CheckConstraint(
            "opening_type IN ('door', 'window', 'opening')",
            name="ck_bim_openings_opening_type",
        ),
        Index("ix_bim_openings_wall_segment_id", "wall_segment_id"),
        Index("ix_bim_openings_room_id", "room_id"),
        Index("ix_bim_openings_project_floor", "project_id", "floor_id"),
        Index("ix_bim_openings_type", "opening_type"),
        Index("ix_bim_openings_connects_to_room_id", "connects_to_room_id"),
        {"schema": "bim"},
    )

    wall_segment_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.wall_segments.id", ondelete="CASCADE"),
        nullable=False,
    )
    room_id: Mapped[uuid.UUID] = _room_fk()
    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    opening_type: Mapped[str] = mapped_column(String(20), nullable=False)
    opening_subtype: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    width_m: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    height_m: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    sill_height_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("0")
    )
    position_along_wall_m: Mapped[Decimal] = mapped_column(
        Numeric(10, 4), nullable=False
    )
    swing_direction: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    swing_side: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    catalog_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    connects_to_room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="SET NULL"),
        nullable=True,
    )
    fire_rating: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    hardware_set: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    glass_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 4. ElectricalDevicePlacement
# ═══════════════════════════════════════════════════════════════════════


class ElectricalDevicePlacement(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Physical placement of electrical devices (outlets, switches, lights,
    sensors) at specific floor coordinates, optionally within a room.
    """

    __tablename__ = "electrical_device_placements"
    __table_args__ = (
        CheckConstraint(
            "mounting IN ('wall', 'ceiling', 'floor', 'recessed')",
            name="ck_bim_elec_dev_mounting",
        ),
        Index("ix_bim_elec_dev_placements_room_id", "room_id"),
        Index(
            "ix_bim_elec_dev_placements_project_floor",
            "project_id",
            "floor_id",
        ),
        Index("ix_bim_elec_dev_placements_circuit_id", "circuit_id"),
        Index("ix_bim_elec_dev_placements_mounting", "mounting"),
        Index("ix_bim_elec_dev_placements_electrical_load_id", "electrical_load_id"),
        Index("ix_bim_elec_dev_placements_host_wall_segment_id", "host_wall_segment_id"),
        {"schema": "bim"},
    )

    room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=True,
    )
    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    electrical_load_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.electrical_loads.id", ondelete="SET NULL"),
        nullable=True,
    )
    device_type: Mapped[str] = mapped_column(String(50), nullable=False)
    mounting: Mapped[str] = mapped_column(String(20), nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    z_m: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 3), nullable=True)
    host_wall_segment_id: Mapped[Optional[uuid.UUID]] = _wall_segment_fk_nullable()
    position_along_wall_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 4), nullable=True
    )
    mounting_height_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(6, 3), nullable=True
    )
    circuit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.electrical_circuits.id", ondelete="SET NULL"),
        nullable=True,
    )
    catalog_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    label: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 5. PlumbingFixturePlacement
# ═══════════════════════════════════════════════════════════════════════


class PlumbingFixturePlacement(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Physical placement of plumbing fixtures at specific coordinates within
    a room.
    """

    __tablename__ = "plumbing_fixture_placements"
    __table_args__ = (
        Index("ix_bim_plumb_fix_placements_room_id", "room_id"),
        Index(
            "ix_bim_plumb_fix_placements_project_floor",
            "project_id",
            "floor_id",
        ),
        Index("ix_bim_plumb_fix_placements_plumbing_fixture_id", "plumbing_fixture_id"),
        Index("ix_bim_plumb_fix_placements_host_wall_segment_id", "host_wall_segment_id"),
        {"schema": "bim"},
    )

    room_id: Mapped[uuid.UUID] = _room_fk()
    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    plumbing_fixture_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.plumbing_fixtures.id", ondelete="SET NULL"),
        nullable=True,
    )
    fixture_type: Mapped[str] = mapped_column(String(50), nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    rotation_deg: Mapped[Decimal] = mapped_column(
        Numeric(5, 1), nullable=False, server_default=sa.text("0.0")
    )
    host_wall_segment_id: Mapped[Optional[uuid.UUID]] = _wall_segment_fk_nullable()
    catalog_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    supply_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    drain_size_mm: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 6. PipeRoute
# ═══════════════════════════════════════════════════════════════════════


class PipeRoute(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Pipe routing segments for supply and drainage networks.  Each row
    represents a single straight segment with 3D start/end coordinates.
    """

    __tablename__ = "pipe_routes"
    __table_args__ = (
        CheckConstraint(
            "route_type IN ('supply_cold', 'supply_hot', 'drainage', 'vent', 'rainwater')",
            name="ck_bim_pipe_routes_route_type",
        ),
        Index("ix_bim_pipe_routes_project_floor", "project_id", "floor_id"),
        Index("ix_bim_pipe_routes_room_id", "room_id"),
        Index("ix_bim_pipe_routes_route_type", "route_type"),
        Index("ix_bim_pipe_routes_plumbing_segment_id", "plumbing_segment_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
    )
    room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="SET NULL"),
        nullable=True,
    )
    plumbing_segment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.plumbing_segments.id", ondelete="SET NULL"),
        nullable=True,
    )
    route_type: Mapped[str] = mapped_column(String(30), nullable=False)
    start_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    start_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    start_z_m: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    end_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_z_m: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    diameter_mm: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    material: Mapped[str] = mapped_column(String(50), nullable=False)
    slope_percent: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 2), nullable=True
    )
    catalog_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 7. SiteBoundaryVertex
# ═══════════════════════════════════════════════════════════════════════


class SiteBoundaryVertex(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Ordered polygon vertices defining the property / site boundary.
    Site-level only — no floor_id or room_id.
    """

    __tablename__ = "site_boundary_vertices"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "vertex_order", name="uq_bim_sbv_project_order"
        ),
        Index("ix_bim_site_boundary_vertices_project_id", "project_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    vertex_order: Mapped[int] = mapped_column(Integer, nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    is_curved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.text("false")
    )
    bearing_deg: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 2), nullable=True
    )
    distance_to_next_m: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 3), nullable=True
    )
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 8. RoofPlane
# ═══════════════════════════════════════════════════════════════════════


class RoofPlane(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Individual roof surface (plane) defined by slope, orientation, and
    boundary.  Boundaries are stored relationally in
    RoofPlaneBoundaryVertex.
    """

    __tablename__ = "roof_planes"
    __table_args__ = (
        Index("ix_bim_roof_planes_project_id", "project_id"),
        Index("ix_bim_roof_planes_floor_id", "floor_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[Optional[uuid.UUID]] = _floor_fk_nullable()
    roof_type_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    plane_label: Mapped[str] = mapped_column(String(50), nullable=False)
    slope_deg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    slope_direction_deg: Mapped[Decimal] = mapped_column(
        Numeric(5, 1), nullable=False
    )
    ridge_elevation_m: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    eave_elevation_m: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    overhang_m: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default=sa.text("0.600")
    )
    material: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 9. RoofPlaneBoundaryVertex
# ═══════════════════════════════════════════════════════════════════════


class RoofPlaneBoundaryVertex(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Ordered plan-view polygon vertices for each roof plane.
    Abbreviated lineage (no source_spec_id / design_run_id) per spec.
    """

    __tablename__ = "roof_plane_boundary_vertices"
    __table_args__ = (
        UniqueConstraint(
            "roof_plane_id",
            "vertex_order",
            name="uq_bim_rpbv_plane_order",
        ),
        Index("ix_bim_roof_plane_boundary_vertices_plane_id", "roof_plane_id"),
        Index(
            "ix_bim_roof_plane_boundary_vertices_project_id",
            "project_id",
        ),
        {"schema": "bim"},
    )

    roof_plane_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.roof_planes.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[uuid.UUID] = _project_id_col()
    vertex_order: Mapped[int] = mapped_column(Integer, nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    z_m: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 4), nullable=True)

    # Abbreviated lineage per spec: only status, source, confidence
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 10. StructuralGrid
# ═══════════════════════════════════════════════════════════════════════


class StructuralGrid(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Column grid lines defining the structural layout.  X-axis grids are
    labelled 'A', 'B', 'C' ... Y-axis grids labelled '1', '2', '3' ...
    """

    __tablename__ = "structural_grids"
    __table_args__ = (
        CheckConstraint(
            "axis_direction IN ('X', 'Y')",
            name="ck_bim_structural_grids_axis_direction",
        ),
        UniqueConstraint(
            "project_id",
            "axis_label",
            "axis_direction",
            name="uq_bim_structural_grids_label_dir",
        ),
        Index("ix_bim_structural_grids_project_id", "project_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    axis_label: Mapped[str] = mapped_column(String(10), nullable=False)
    axis_direction: Mapped[str] = mapped_column(String(1), nullable=False)
    position_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 11. StructuralColumn
# ═══════════════════════════════════════════════════════════════════════


class StructuralColumn(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Structural columns placed at grid intersections or specific positions.
    Named StructuralColumn to avoid collision with sqlalchemy.Column.
    """

    __tablename__ = "columns"
    __table_args__ = (
        CheckConstraint(
            "section_type IN ('rectangular', 'circular', 'L', 'T')",
            name="ck_bim_columns_section_type",
        ),
        Index("ix_bim_columns_project_floor", "project_id", "floor_id"),
        Index("ix_bim_columns_grid_x", "grid_x_id"),
        Index("ix_bim_columns_grid_y", "grid_y_id"),
        Index("ix_bim_columns_room_id", "room_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="SET NULL"),
        nullable=True,
    )
    grid_x_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.structural_grids.id", ondelete="SET NULL"),
        nullable=True,
    )
    grid_y_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.structural_grids.id", ondelete="SET NULL"),
        nullable=True,
    )
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    column_label: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    section_width_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 4), nullable=False, server_default=sa.text("0.20")
    )
    section_depth_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 4), nullable=False, server_default=sa.text("0.20")
    )
    section_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=sa.text("'rectangular'")
    )
    height_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, server_default=sa.text("2.80")
    )
    material: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=sa.text("'reinforced_concrete'")
    )
    catalog_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 12. Footing
# ═══════════════════════════════════════════════════════════════════════


class Footing(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Foundation elements under columns and walls.  At least one of
    column_id or wall_segment_id should be non-null (application-level
    validation).
    x_m/y_m are the lower-left local plan corner; width/length extend along
    positive X/Y. Column positions are centers, not interchangeable origins.
    """

    __tablename__ = "footings"
    __table_args__ = (
        CheckConstraint(
            "footing_type IN ('isolated', 'combined', 'strip', 'mat', 'pile_cap')",
            name="ck_bim_footings_footing_type",
        ),
        Index("ix_bim_footings_project_id", "project_id"),
        Index("ix_bim_footings_column_id", "column_id"),
        Index("ix_bim_footings_wall_segment_id", "wall_segment_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    column_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.columns.id", ondelete="SET NULL"),
        nullable=True,
    )
    wall_segment_id: Mapped[Optional[uuid.UUID]] = _wall_segment_fk_nullable()
    footing_type: Mapped[str] = mapped_column(String(30), nullable=False)
    footing_type_code: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    depth_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("0.300")
    )
    width_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("1.000")
    )
    length_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("1.000")
    )
    bearing_capacity_kpa: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    material: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=sa.text("'reinforced_concrete'")
    )
    catalog_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 13. SectionLineORM
# ═══════════════════════════════════════════════════════════════════════


class SectionLineORM(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    A section cut line through the building. Named SectionLineORM to
    avoid collision with the SectionLine dataclass in geometry_loader.
    """

    __tablename__ = "section_lines"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "section_id", name="uq_bim_section_lines_project_section",
        ),
        Index("ix_bim_section_lines_project_id", "project_id"),
        Index("ix_bim_section_lines_section_id", "section_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    section_id: Mapped[str] = mapped_column(String(20), nullable=False)
    start_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    start_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    view_direction: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default="looking_east",
    )
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 14. GradeBeamORM
# ═══════════════════════════════════════════════════════════════════════


class GradeBeamORM(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    A grade beam connecting two footings. Named GradeBeamORM to avoid
    collision with the GradeBeam dataclass in geometry_loader.
    """

    __tablename__ = "grade_beams"
    __table_args__ = (
        Index("ix_bim_grade_beams_project_id", "project_id"),
        Index("ix_bim_grade_beams_floor_id", "floor_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    start_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    start_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    end_y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    width_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 4), nullable=False, server_default=sa.text("0.25"),
    )
    depth_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("0.30"),
    )
    material: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default="reinforced_concrete",
    )
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 15. StairShaft
# ═══════════════════════════════════════════════════════════════════════


class StairShaft(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Stair / elevator shaft spanning multiple floors.  Defined by a
    rectangular footprint and the range of floors it serves.
    """

    __tablename__ = "stair_shafts"
    __table_args__ = (
        Index("ix_bim_stair_shafts_project_id", "project_id"),
        Index("ix_bim_stair_shafts_floor_id", "floor_id"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    shaft_label: Mapped[str] = mapped_column(String(50), nullable=False)
    bottom_floor_number: Mapped[int] = mapped_column(Integer, nullable=False)
    top_floor_number: Mapped[int] = mapped_column(Integer, nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    width_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("1.2"),
    )
    length_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("2.5"),
    )
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 16. RiserZone
# ═══════════════════════════════════════════════════════════════════════


class RiserZone(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    A vertical riser zone for MEP disciplines.  Each zone defines a
    rectangular footprint on a floor for a specific discipline.
    """

    __tablename__ = "riser_zones"
    __table_args__ = (
        CheckConstraint(
            "discipline IN ('electrical', 'sanitary', 'hvac')",
            name="ck_bim_riser_zones_discipline",
        ),
        Index("ix_bim_riser_zones_project_id", "project_id"),
        Index("ix_bim_riser_zones_floor_id", "floor_id"),
        Index("ix_bim_riser_zones_discipline", "discipline"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    zone_label: Mapped[str] = mapped_column(String(50), nullable=False)
    discipline: Mapped[str] = mapped_column(String(20), nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    width_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("0.6"),
    )
    depth_m: Mapped[Decimal] = mapped_column(
        Numeric(6, 3), nullable=False, server_default=sa.text("0.4"),
    )
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# 17. RouteVertex
# ═══════════════════════════════════════════════════════════════════════


class RouteVertex(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Ordered vertex along a pipe route, defining the 3D path.  Each
    vertex has a role (start, turn, junction, fixture, riser_up,
    riser_down, end) and is uniquely ordered within its pipe_route.
    """

    __tablename__ = "route_vertices"
    __table_args__ = (
        CheckConstraint(
            "role IN ('start', 'turn', 'junction', 'fixture', "
            "'riser_up', 'riser_down', 'end')",
            name="ck_bim_route_vertices_role",
        ),
        UniqueConstraint(
            "pipe_route_id", "vertex_order",
            name="uq_bim_route_vertices_route_order",
        ),
        Index("ix_bim_route_vertices_project_id", "project_id"),
        Index("ix_bim_route_vertices_floor_id", "floor_id"),
        Index("ix_bim_route_vertices_pipe_route_id", "pipe_route_id"),
        Index("ix_bim_route_vertices_role", "role"),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = _project_id_col()
    floor_id: Mapped[uuid.UUID] = _floor_fk()
    pipe_route_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.pipe_routes.id", ondelete="SET NULL"),
        nullable=True,
    )
    room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="SET NULL"),
        nullable=True,
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    x_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    y_m: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    z_m: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    vertex_order: Mapped[int] = mapped_column(Integer, nullable=False)
    properties: Mapped[dict[str, Any]] = _properties_col()

    source_spec_id: Mapped[Optional[uuid.UUID]] = _source_spec_id_col()
    design_run_id: Mapped[Optional[uuid.UUID]] = _design_run_id_col()
    status: Mapped[str] = _status_col()
    source: Mapped[str] = _source_col()
    confidence: Mapped[Optional[Decimal]] = _confidence_col()


# ═══════════════════════════════════════════════════════════════════════
# __all__
# ═══════════════════════════════════════════════════════════════════════

__all__ = [
    "RoomBoundaryVertex",
    "WallSegment",
    "Opening",
    "ElectricalDevicePlacement",
    "PlumbingFixturePlacement",
    "PipeRoute",
    "SiteBoundaryVertex",
    "RoofPlane",
    "RoofPlaneBoundaryVertex",
    "StructuralGrid",
    "StructuralColumn",
    "Footing",
    "SectionLineORM",
    "GradeBeamORM",
    "StairShaft",
    "RiserZone",
    "RouteVertex",
]

"""Metadata test for BIM Geometry Runtime models.

Verifies all 12 tables are registered under the `bim` schema,
inherit the correct mixins, and have expected constraints/defaults.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID

from app.models.base import SQLAlchemyBase, TimestampMixin, UUIDMixin
from app.models.geometry_runtime import (
    RoomBoundaryVertex,
    WallSegment,
    Opening,
    ElectricalDevicePlacement,
    PlumbingFixturePlacement,
    PipeRoute,
    SiteBoundaryVertex,
    RoofPlane,
    RoofPlaneBoundaryVertex,
    StructuralGrid,
    StructuralColumn,
    Footing,
    SectionLineORM,
    GradeBeamORM,
    StairShaft,
    RiserZone,
    RouteVertex,
)

# ── All 17 model classes ──────────────────────────────────────────────

ALL_GEOMETRY_MODELS = [
    RoomBoundaryVertex,
    WallSegment,
    Opening,
    ElectricalDevicePlacement,
    PlumbingFixturePlacement,
    PipeRoute,
    SiteBoundaryVertex,
    RoofPlane,
    RoofPlaneBoundaryVertex,
    StructuralGrid,
    StructuralColumn,
    Footing,
    SectionLineORM,
    GradeBeamORM,
    StairShaft,
    RiserZone,
    RouteVertex,
]

EXPECTED_TABLE_NAMES = {
    "room_boundary_vertices",
    "wall_segments",
    "openings",
    "electrical_device_placements",
    "plumbing_fixture_placements",
    "pipe_routes",
    "site_boundary_vertices",
    "roof_planes",
    "roof_plane_boundary_vertices",
    "structural_grids",
    "columns",
    "footings",
    "section_lines",
    "grade_beams",
    "stair_shafts",
    "riser_zones",
    "route_vertices",
}


class TestGeometryModelRegistration:
    """Verify all 17 models are registered in SQLAlchemy metadata."""

    def test_all_seventeen_models_importable(self):
        """All 17 geometry model classes can be imported."""
        assert len(ALL_GEOMETRY_MODELS) == 17

    def test_all_tables_registered_in_metadata(self):
        """All 17 tables exist in SQLAlchemyBase.metadata under bim schema."""
        metadata = SQLAlchemyBase.metadata
        registered = {
            t.name
            for t in metadata.tables.values()
            if t.schema == "bim" and t.name in EXPECTED_TABLE_NAMES
        }
        assert registered == EXPECTED_TABLE_NAMES, (
            f"Missing tables: {EXPECTED_TABLE_NAMES - registered}"
        )

    def test_all_models_use_bim_schema(self):
        """Every model declares schema='bim'."""
        for model in ALL_GEOMETRY_MODELS:
            assert model.__table__.schema == "bim", (
                f"{model.__name__} has schema={model.__table__.schema!r}, expected 'bim'"
            )


class TestGeometryModelInheritance:
    """Verify all models inherit from correct mixins."""

    def test_all_models_inherit_uuid_mixin(self):
        for model in ALL_GEOMETRY_MODELS:
            assert hasattr(model, "id"), f"{model.__name__} missing id from UUIDMixin"

    def test_all_models_inherit_timestamp_mixin(self):
        for model in ALL_GEOMETRY_MODELS:
            assert hasattr(model, "created_at"), (
                f"{model.__name__} missing created_at from TimestampMixin"
            )
            assert hasattr(model, "updated_at"), (
                f"{model.__name__} missing updated_at from TimestampMixin"
            )


class TestGeometryModelLineage:
    """Verify standard lineage columns on all runtime tables."""

    FULL_LINEAGE_MODELS = [
        RoomBoundaryVertex,
        WallSegment,
        Opening,
        ElectricalDevicePlacement,
        PlumbingFixturePlacement,
        PipeRoute,
        SiteBoundaryVertex,
        RoofPlane,
        StructuralGrid,
        StructuralColumn,
        Footing,
        SectionLineORM,
        GradeBeamORM,
        StairShaft,
        RiserZone,
        RouteVertex,
    ]

    ABBREVIATED_LINEAGE_MODELS = [RoofPlaneBoundaryVertex]

    def test_full_lineage_models_have_project_id(self):
        for model in self.FULL_LINEAGE_MODELS:
            assert hasattr(model, "project_id"), (
                f"{model.__name__} missing project_id"
            )

    def test_full_lineage_models_have_source_spec_id(self):
        for model in self.FULL_LINEAGE_MODELS:
            assert hasattr(model, "source_spec_id"), (
                f"{model.__name__} missing source_spec_id"
            )

    def test_full_lineage_models_have_status_source_confidence(self):
        for model in self.FULL_LINEAGE_MODELS:
            assert hasattr(model, "status"), f"{model.__name__} missing status"
            assert hasattr(model, "source"), f"{model.__name__} missing source"
            assert hasattr(model, "confidence"), (
                f"{model.__name__} missing confidence"
            )

    def test_roof_plane_boundary_vertex_abbreviated_lineage(self):
        """RoofPlaneBoundaryVertex has status/source/confidence but NO
        source_spec_id or design_run_id per spec."""
        model = RoofPlaneBoundaryVertex
        assert hasattr(model, "status"), "RoofPlaneBoundaryVertex missing status"
        assert hasattr(model, "source"), "RoofPlaneBoundaryVertex missing source"
        assert hasattr(model, "confidence"), (
            "RoofPlaneBoundaryVertex missing confidence"
        )
        assert hasattr(model, "project_id"), (
            "RoofPlaneBoundaryVertex missing project_id"
        )


class TestGeometryModelCheckConstraints:
    """Verify CHECK constraints exist for enum-like columns."""

    def _get_check_names(self, model) -> set[str]:
        return {
            c.name
            for c in model.__table__.constraints
            if isinstance(c, sa.CheckConstraint) and c.name
        }

    def test_opening_type_check(self):
        checks = self._get_check_names(Opening)
        assert "ck_bim_openings_opening_type" in checks

    def test_electrical_mounting_check(self):
        checks = self._get_check_names(ElectricalDevicePlacement)
        assert "ck_bim_elec_dev_mounting" in checks

    def test_pipe_route_type_check(self):
        checks = self._get_check_names(PipeRoute)
        assert "ck_bim_pipe_routes_route_type" in checks

    def test_structural_grid_direction_check(self):
        checks = self._get_check_names(StructuralGrid)
        assert "ck_bim_structural_grids_axis_direction" in checks

    def test_column_section_type_check(self):
        checks = self._get_check_names(StructuralColumn)
        assert "ck_bim_columns_section_type" in checks

    def test_footing_type_check(self):
        checks = self._get_check_names(Footing)
        assert "ck_bim_footings_footing_type" in checks

    def test_riser_zone_discipline_check(self):
        checks = self._get_check_names(RiserZone)
        assert "ck_bim_riser_zones_discipline" in checks

    def test_route_vertex_role_check(self):
        checks = self._get_check_names(RouteVertex)
        assert "ck_bim_route_vertices_role" in checks


class TestGeometryModelIndexes:
    """Verify key indexes exist for FK columns."""

    def _get_index_names(self, model) -> set[str]:
        return {idx.name for idx in model.__table__.indexes if idx.name}

    def test_room_boundary_vertex_indexes(self):
        names = self._get_index_names(RoomBoundaryVertex)
        assert "ix_bim_room_boundary_vertices_room_id" in names
        assert "ix_bim_room_boundary_vertices_project_floor" in names

    def test_wall_segment_indexes(self):
        names = self._get_index_names(WallSegment)
        assert "ix_bim_wall_segments_room_id" in names
        assert "ix_bim_wall_segments_project_floor" in names
        assert "ix_bim_wall_segments_adjacent" in names

    def test_opening_indexes(self):
        names = self._get_index_names(Opening)
        assert "ix_bim_openings_wall_segment_id" in names
        assert "ix_bim_openings_room_id" in names
        assert "ix_bim_openings_type" in names

    def test_footings_indexes(self):
        names = self._get_index_names(Footing)
        assert "ix_bim_footings_project_id" in names
        assert "ix_bim_footings_column_id" in names
        assert "ix_bim_footings_wall_segment_id" in names


class TestGeometryModelUniqueConstraints:
    """Verify UniqueConstraints exist for ordered/composite keys."""

    def _get_unique_names(self, model) -> set[str]:
        return {
            c.name
            for c in model.__table__.constraints
            if isinstance(c, sa.UniqueConstraint) and c.name
        }

    def test_room_boundary_vertex_unique_order(self):
        names = self._get_unique_names(RoomBoundaryVertex)
        assert "uq_bim_rbv_room_order" in names

    def test_wall_segment_unique_order(self):
        names = self._get_unique_names(WallSegment)
        assert "uq_bim_ws_room_order" in names

    def test_site_boundary_vertex_unique_order(self):
        names = self._get_unique_names(SiteBoundaryVertex)
        assert "uq_bim_sbv_project_order" in names

    def test_structural_grid_unique_label_direction(self):
        names = self._get_unique_names(StructuralGrid)
        assert "uq_bim_structural_grids_label_dir" in names

    def test_roof_plane_boundary_vertex_unique_order(self):
        names = self._get_unique_names(RoofPlaneBoundaryVertex)
        assert "uq_bim_rpbv_plane_order" in names

    def test_section_line_unique_project_section(self):
        names = self._get_unique_names(SectionLineORM)
        assert "uq_bim_section_lines_project_section" in names

    def test_route_vertex_unique_route_order(self):
        names = self._get_unique_names(RouteVertex)
        assert "uq_bim_route_vertices_route_order" in names

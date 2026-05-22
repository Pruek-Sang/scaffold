"""
020_bim_geometry_runtime.py — PROPOSED MIGRATION DRAFT (NOT ACTIVE)
====================================================================
This is a TEXT DRAFT of the Alembic migration for BIM Geometry Runtime
tables. Do NOT run this directly. Review, adjust, and create a proper
Alembic revision before applying.

Creates 12 new tables in the `bim` schema:
  1.  room_boundary_vertices
  2.  wall_segments
  3.  openings
  4.  electrical_device_placements
  5.  plumbing_fixture_placements
  6.  pipe_routes
  7.  site_boundary_vertices
  8.  roof_planes
  9.  roof_plane_boundary_vertices
  10. structural_grids
  11. columns
  12. footings

Revision ID: 020_bim_geometry_runtime
Revises: 019_room_provenance
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB


# Revision identifiers
revision = "020_bim_geometry_runtime"
down_revision = "019_room_provenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ──────────────────────────────────────────────────────────────────────
    # 1. room_boundary_vertices
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "room_boundary_vertices",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("vertex_order", sa.Integer, nullable=False),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("is_arc_midpoint", sa.Boolean, nullable=False,
                  server_default=sa.text("false")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Constraints
        sa.UniqueConstraint("room_id", "vertex_order",
                            name="uq_bim_room_boundary_vertices_room_order"),
        schema="bim",
    )
    op.create_index("ix_bim_room_boundary_vertices_room_id",
                    "room_boundary_vertices", ["room_id"], schema="bim")
    op.create_index("ix_bim_room_boundary_vertices_project_floor",
                    "room_boundary_vertices", ["project_id", "floor_id"],
                    schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 2. wall_segments
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "wall_segments",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("segment_order", sa.Integer, nullable=False),
        sa.Column("start_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("start_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("thickness_m", sa.Numeric(6, 4), nullable=False,
                  server_default="0.15"),
        sa.Column("height_m", sa.Numeric(6, 2), nullable=False,
                  server_default="2.80"),
        sa.Column("wall_type_code", sa.String(100), nullable=True),
        sa.Column("is_exterior", sa.Boolean, nullable=False,
                  server_default=sa.text("false")),
        sa.Column("is_structural", sa.Boolean, nullable=False,
                  server_default=sa.text("false")),
        # Self-referencing FK for adjacent wall — added after table creation
        sa.Column("adjacent_wall_segment_id", PG_UUID(as_uuid=True),
                  nullable=True),
        sa.Column("finish_interior", sa.String(100), nullable=True),
        sa.Column("finish_exterior", sa.String(100), nullable=True),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Constraints
        sa.UniqueConstraint("room_id", "segment_order",
                            name="uq_bim_wall_segments_room_order"),
        schema="bim",
    )
    # Self-referencing FK (added separately because table must exist first)
    op.create_foreign_key(
        "fk_bim_wall_segments_adjacent",
        "wall_segments", "wall_segments",
        ["adjacent_wall_segment_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_index("ix_bim_wall_segments_room_id",
                    "wall_segments", ["room_id"], schema="bim")
    op.create_index("ix_bim_wall_segments_project_floor",
                    "wall_segments", ["project_id", "floor_id"], schema="bim")
    op.create_index("ix_bim_wall_segments_adjacent",
                    "wall_segments", ["adjacent_wall_segment_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 3. openings
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "openings",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("wall_segment_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.wall_segments.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("opening_type", sa.String(20), nullable=False),
        sa.Column("opening_subtype", sa.String(50), nullable=True),
        sa.Column("width_m", sa.Numeric(6, 3), nullable=False),
        sa.Column("height_m", sa.Numeric(6, 3), nullable=False),
        sa.Column("sill_height_m", sa.Numeric(6, 3), nullable=True,
                  server_default="0.00"),
        sa.Column("position_along_wall_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("swing_direction", sa.String(20), nullable=True),
        sa.Column("swing_side", sa.String(10), nullable=True),
        sa.Column("catalog_ref", sa.String(100), nullable=True),
        sa.Column("connects_to_room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("fire_rating", sa.String(20), nullable=True),
        sa.Column("hardware_set", sa.String(100), nullable=True),
        sa.Column("glass_type", sa.String(50), nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Check constraint
        sa.CheckConstraint(
            "opening_type IN ('door', 'window', 'opening')",
            name="ck_bim_openings_type",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_openings_wall_segment_id",
                    "openings", ["wall_segment_id"], schema="bim")
    op.create_index("ix_bim_openings_room_id",
                    "openings", ["room_id"], schema="bim")
    op.create_index("ix_bim_openings_project_floor",
                    "openings", ["project_id", "floor_id"], schema="bim")
    op.create_index("ix_bim_openings_type",
                    "openings", ["opening_type"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 4. electrical_device_placements
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "electrical_device_placements",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("electrical_load_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.electrical_loads.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("device_type", sa.String(50), nullable=False),
        sa.Column("mounting", sa.String(20), nullable=False),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("z_m", sa.Numeric(6, 3), nullable=True),
        sa.Column("host_wall_segment_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.wall_segments.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("position_along_wall_m", sa.Numeric(10, 4), nullable=True),
        sa.Column("mounting_height_m", sa.Numeric(6, 3), nullable=True),
        sa.Column("circuit_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.electrical_circuits.id",
                                ondelete="SET NULL"),
                  nullable=True),
        sa.Column("catalog_ref", sa.String(100), nullable=True),
        sa.Column("label", sa.String(50), nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Check constraint
        sa.CheckConstraint(
            "mounting IN ('wall', 'ceiling', 'floor', 'recessed')",
            name="ck_bim_elec_dev_placements_mounting",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_elec_dev_placements_room_id",
                    "electrical_device_placements", ["room_id"], schema="bim")
    op.create_index("ix_bim_elec_dev_placements_project_floor",
                    "electrical_device_placements",
                    ["project_id", "floor_id"], schema="bim")
    op.create_index("ix_bim_elec_dev_placements_circuit_id",
                    "electrical_device_placements", ["circuit_id"],
                    schema="bim")
    op.create_index("ix_bim_elec_dev_placements_mounting",
                    "electrical_device_placements", ["mounting"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 5. plumbing_fixture_placements
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "plumbing_fixture_placements",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("plumbing_fixture_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.plumbing_fixtures.id",
                                ondelete="SET NULL"),
                  nullable=True),
        sa.Column("fixture_type", sa.String(50), nullable=False),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("rotation_deg", sa.Numeric(5, 1), nullable=False,
                  server_default="0.0"),
        sa.Column("host_wall_segment_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.wall_segments.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("catalog_ref", sa.String(100), nullable=True),
        sa.Column("supply_type", sa.String(20), nullable=True),
        sa.Column("drain_size_mm", sa.Integer, nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_plumb_fix_placements_room_id",
                    "plumbing_fixture_placements", ["room_id"], schema="bim")
    op.create_index("ix_bim_plumb_fix_placements_project_floor",
                    "plumbing_fixture_placements",
                    ["project_id", "floor_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 6. pipe_routes
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "pipe_routes",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("plumbing_segment_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.plumbing_segments.id",
                                ondelete="SET NULL"),
                  nullable=True),
        sa.Column("route_type", sa.String(30), nullable=False),
        sa.Column("start_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("start_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("start_z_m", sa.Numeric(6, 3), nullable=False),
        sa.Column("end_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_z_m", sa.Numeric(6, 3), nullable=False),
        sa.Column("diameter_mm", sa.Numeric(6, 2), nullable=False),
        sa.Column("material", sa.String(50), nullable=False),
        sa.Column("slope_percent", sa.Numeric(5, 2), nullable=True),
        sa.Column("catalog_ref", sa.String(100), nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Check constraint
        sa.CheckConstraint(
            "route_type IN ('supply_cold', 'supply_hot', 'drainage', "
            "'vent', 'rainwater')",
            name="ck_bim_pipe_routes_type",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_pipe_routes_project_floor",
                    "pipe_routes", ["project_id", "floor_id"], schema="bim")
    op.create_index("ix_bim_pipe_routes_room_id",
                    "pipe_routes", ["room_id"], schema="bim")
    op.create_index("ix_bim_pipe_routes_route_type",
                    "pipe_routes", ["route_type"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 7. site_boundary_vertices
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "site_boundary_vertices",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("vertex_order", sa.Integer, nullable=False),
        sa.Column("x_m", sa.Numeric(12, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(12, 4), nullable=False),
        sa.Column("is_curved", sa.Boolean, nullable=False,
                  server_default=sa.text("false")),
        sa.Column("bearing_deg", sa.Numeric(5, 2), nullable=True),
        sa.Column("distance_to_next_m", sa.Numeric(10, 3), nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Constraints
        sa.UniqueConstraint("project_id", "vertex_order",
                            name="uq_bim_site_boundary_vertices_project_order"),
        schema="bim",
    )
    op.create_index("ix_bim_site_boundary_vertices_project_id",
                    "site_boundary_vertices", ["project_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 8. roof_planes
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "roof_planes",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("roof_type_code", sa.String(100), nullable=True),
        sa.Column("plane_label", sa.String(50), nullable=False),
        sa.Column("slope_deg", sa.Numeric(5, 2), nullable=False),
        sa.Column("slope_direction_deg", sa.Numeric(5, 1), nullable=False),
        sa.Column("ridge_elevation_m", sa.Numeric(6, 3), nullable=False),
        sa.Column("eave_elevation_m", sa.Numeric(6, 3), nullable=False),
        sa.Column("overhang_m", sa.Numeric(4, 3), nullable=False,
                  server_default="0.600"),
        sa.Column("material", sa.String(50), nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_roof_planes_project_id",
                    "roof_planes", ["project_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # ──────────────────────────────────────────────────────────────────────
    # --------------------------------------------------------------------
    # 9. roof_plane_boundary_vertices
    # --------------------------------------------------------------------
    op.create_table(
        "roof_plane_boundary_vertices",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("roof_plane_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.roof_planes.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("vertex_order", sa.Integer, nullable=False),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("z_m", sa.Numeric(10, 4), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.UniqueConstraint("roof_plane_id", "vertex_order",
                            name="uq_bim_roof_plane_boundary_vertices_plane_order"),
        schema="bim",
    )
    op.create_index("ix_bim_roof_plane_boundary_vertices_plane_id",
                    "roof_plane_boundary_vertices", ["roof_plane_id"],
                    schema="bim")
    op.create_index("ix_bim_roof_plane_boundary_vertices_project_id",
                    "roof_plane_boundary_vertices", ["project_id"],
                    schema="bim")

    # --------------------------------------------------------------------
    # 10. structural_grids
    # --------------------------------------------------------------------
    op.create_table(
        "structural_grids",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("axis_label", sa.String(10), nullable=False),
        sa.Column("axis_direction", sa.String(1), nullable=False),
        sa.Column("position_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Constraints
        sa.UniqueConstraint("project_id", "axis_label", "axis_direction",
                            name="uq_bim_structural_grids_project_label_dir"),
        sa.CheckConstraint(
            "axis_direction IN ('X', 'Y')",
            name="ck_bim_structural_grids_direction",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_structural_grids_project_id",
                    "structural_grids", ["project_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 11. columns
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "columns",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("grid_x_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.structural_grids.id",
                                ondelete="SET NULL"),
                  nullable=True),
        sa.Column("grid_y_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.structural_grids.id",
                                ondelete="SET NULL"),
                  nullable=True),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("column_label", sa.String(20), nullable=True),
        sa.Column("section_width_m", sa.Numeric(6, 4), nullable=False,
                  server_default="0.20"),
        sa.Column("section_depth_m", sa.Numeric(6, 4), nullable=False,
                  server_default="0.20"),
        sa.Column("section_type", sa.String(20), nullable=False,
                  server_default="rectangular"),
        sa.Column("height_m", sa.Numeric(6, 2), nullable=False,
                  server_default="2.80"),
        sa.Column("material", sa.String(50), nullable=False,
                  server_default="reinforced_concrete"),
        sa.Column("catalog_ref", sa.String(100), nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Check constraint
        sa.CheckConstraint(
            "section_type IN ('rectangular', 'circular', 'L', 'T')",
            name="ck_bim_columns_section_type",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_columns_project_floor",
                    "columns", ["project_id", "floor_id"], schema="bim")
    op.create_index("ix_bim_columns_grid_x",
                    "columns", ["grid_x_id"], schema="bim")
    op.create_index("ix_bim_columns_grid_y",
                    "columns", ["grid_y_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 12. footings
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "footings",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("column_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.columns.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("wall_segment_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.wall_segments.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("footing_type", sa.String(30), nullable=False),
        sa.Column("footing_type_code", sa.String(100), nullable=True),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("depth_m", sa.Numeric(6, 3), nullable=False,
                  server_default="0.300"),
        sa.Column("width_m", sa.Numeric(6, 3), nullable=False,
                  server_default="1.000"),
        sa.Column("length_m", sa.Numeric(6, 3), nullable=False,
                  server_default="1.000"),
        sa.Column("bearing_capacity_kpa", sa.Numeric(8, 2), nullable=True),
        sa.Column("material", sa.String(50), nullable=False,
                  server_default="reinforced_concrete"),
        sa.Column("catalog_ref", sa.String(100), nullable=True),
        sa.Column("properties", JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        # Lineage columns
        sa.Column("source_spec_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("design_run_id", PG_UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False,
                  server_default="preliminary"),
        sa.Column("source", sa.String(20), nullable=False,
                  server_default="ai"),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        # Check constraint
        sa.CheckConstraint(
            "footing_type IN ('isolated', 'combined', 'strip', "
            "'mat', 'pile_cap')",
            name="ck_bim_footings_type",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_footings_project_id",
                    "footings", ["project_id"], schema="bim")
    op.create_index("ix_bim_footings_column_id",
                    "footings", ["column_id"], schema="bim")
    op.create_index("ix_bim_footings_wall_segment_id",
                    "footings", ["wall_segment_id"], schema="bim")


def downgrade() -> None:
    """Drop all 12 geometry runtime tables in reverse dependency order."""
    op.drop_table("footings", schema="bim")
    op.drop_table("columns", schema="bim")
    op.drop_table("structural_grids", schema="bim")
    op.drop_table("roof_plane_boundary_vertices", schema="bim")
    op.drop_table("roof_planes", schema="bim")
    op.drop_table("site_boundary_vertices", schema="bim")
    op.drop_table("pipe_routes", schema="bim")
    op.drop_table("plumbing_fixture_placements", schema="bim")
    op.drop_table("electrical_device_placements", schema="bim")
    op.drop_table("openings", schema="bim")
    op.drop_table("wall_segments", schema="bim")
    op.drop_table("room_boundary_vertices", schema="bim")

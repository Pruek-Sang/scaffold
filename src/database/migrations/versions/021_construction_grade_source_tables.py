"""
021_construction_grade_source_tables.py
========================================
Adds level_z_m, z_top_m, slab_thickness_m to bim.floors and creates
5 new tables in the `bim` schema:
  1. section_lines
  2. grade_beams
  3. stair_shafts
  4. riser_zones
  5. route_vertices

Revision ID: 021_construction_grade_source_tables
Revises: 020_bim_geometry_runtime
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, JSONB


# Revision identifiers
revision = "021_construction_grade_source_tables"
down_revision = "020_bim_geometry_runtime"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ──────────────────────────────────────────────────────────────────────
    # Floor column additions
    # ──────────────────────────────────────────────────────────────────────
    with op.batch_alter_table("floors", schema="bim") as batch_op:
        batch_op.add_column(
            sa.Column(
                "level_z_m", sa.Numeric(6, 3), nullable=True,
                comment="Finished floor level elevation in meters (MSL)",
            ),
        )
        batch_op.add_column(
            sa.Column(
                "z_top_m", sa.Numeric(6, 3), nullable=True,
                comment="Top of structural slab elevation in meters",
            ),
        )
        batch_op.add_column(
            sa.Column(
                "slab_thickness_m", sa.Numeric(6, 3), nullable=True,
                server_default=sa.text("0.150"),
                comment="Structural slab thickness in meters",
            ),
        )

    # ──────────────────────────────────────────────────────────────────────
    # 1. section_lines
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "section_lines",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("section_id", sa.String(20), nullable=False),
        sa.Column("start_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("start_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("view_direction", sa.String(30), nullable=False,
                  server_default="looking_east"),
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
        sa.UniqueConstraint("project_id", "section_id",
                            name="uq_bim_section_lines_project_section"),
        schema="bim",
    )
    op.create_index("ix_bim_section_lines_project_id",
                    "section_lines", ["project_id"], schema="bim")
    op.create_index("ix_bim_section_lines_section_id",
                    "section_lines", ["section_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 2. grade_beams
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "grade_beams",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("start_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("start_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("end_y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("width_m", sa.Numeric(6, 4), nullable=False,
                  server_default="0.25"),
        sa.Column("depth_m", sa.Numeric(6, 3), nullable=False,
                  server_default="0.30"),
        sa.Column("material", sa.String(50), nullable=False,
                  server_default="reinforced_concrete"),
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
    op.create_index("ix_bim_grade_beams_project_id",
                    "grade_beams", ["project_id"], schema="bim")
    op.create_index("ix_bim_grade_beams_floor_id",
                    "grade_beams", ["floor_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 3. stair_shafts
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "stair_shafts",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("shaft_label", sa.String(50), nullable=False),
        sa.Column("bottom_floor_number", sa.Integer, nullable=False),
        sa.Column("top_floor_number", sa.Integer, nullable=False),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("width_m", sa.Numeric(6, 3), nullable=False,
                  server_default="1.2"),
        sa.Column("length_m", sa.Numeric(6, 3), nullable=False,
                  server_default="2.5"),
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
    op.create_index("ix_bim_stair_shafts_project_id",
                    "stair_shafts", ["project_id"], schema="bim")
    op.create_index("ix_bim_stair_shafts_floor_id",
                    "stair_shafts", ["floor_id"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 4. riser_zones
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "riser_zones",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("zone_label", sa.String(50), nullable=False),
        sa.Column("discipline", sa.String(20), nullable=False),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("width_m", sa.Numeric(6, 3), nullable=False,
                  server_default="0.6"),
        sa.Column("depth_m", sa.Numeric(6, 3), nullable=False,
                  server_default="0.4"),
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
            "discipline IN ('electrical', 'sanitary', 'hvac')",
            name="ck_bim_riser_zones_discipline",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_riser_zones_project_id",
                    "riser_zones", ["project_id"], schema="bim")
    op.create_index("ix_bim_riser_zones_floor_id",
                    "riser_zones", ["floor_id"], schema="bim")
    op.create_index("ix_bim_riser_zones_discipline",
                    "riser_zones", ["discipline"], schema="bim")

    # ──────────────────────────────────────────────────────────────────────
    # 5. route_vertices
    # ──────────────────────────────────────────────────────────────────────
    op.create_table(
        "route_vertices",
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True,
                  server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("project_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("pipe_route_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.pipe_routes.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("room_id", PG_UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("x_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("y_m", sa.Numeric(10, 4), nullable=False),
        sa.Column("z_m", sa.Numeric(6, 3), nullable=False),
        sa.Column("vertex_order", sa.Integer, nullable=False),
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
        sa.UniqueConstraint("pipe_route_id", "vertex_order",
                            name="uq_bim_route_vertices_route_order"),
        sa.CheckConstraint(
            "role IN ('start', 'turn', 'junction', 'fixture', "
            "'riser_up', 'riser_down', 'end')",
            name="ck_bim_route_vertices_role",
        ),
        schema="bim",
    )
    op.create_index("ix_bim_route_vertices_project_id",
                    "route_vertices", ["project_id"], schema="bim")
    op.create_index("ix_bim_route_vertices_floor_id",
                    "route_vertices", ["floor_id"], schema="bim")
    op.create_index("ix_bim_route_vertices_pipe_route_id",
                    "route_vertices", ["pipe_route_id"], schema="bim")
    op.create_index("ix_bim_route_vertices_role",
                    "route_vertices", ["role"], schema="bim")


def downgrade() -> None:
    """Drop 5 construction/grade/source tables in reverse dependency order,
    then revert Floor column additions."""
    op.drop_table("route_vertices", schema="bim")
    op.drop_table("riser_zones", schema="bim")
    op.drop_table("stair_shafts", schema="bim")
    op.drop_table("grade_beams", schema="bim")
    op.drop_table("section_lines", schema="bim")

    with op.batch_alter_table("floors", schema="bim") as batch_op:
        batch_op.drop_column("slab_thickness_m")
        batch_op.drop_column("z_top_m")
        batch_op.drop_column("level_z_m")

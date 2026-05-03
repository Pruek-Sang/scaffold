"""
Phase 4 — Discipline Runtime (7 tables)
=========================================
Revision ID: 004_discipline_runtime
Revises: 003_bim_core_chat

Creates (all in `bim` schema — schema already exists from Wave 0):

  1. bim.electrical_loads          — Per-room electrical loads
  2. bim.electrical_circuits       — Grouped circuits
  3. bim.electrical_circuit_loads  — Junction: circuit ↔ load
  4. bim.plumbing_fixtures         — Per-room plumbing fixtures
  5. bim.plumbing_segments         — Pipe network edges
  6. bim.structural_elements       — Beams, columns, slabs
  7. bim.solar_components          — Panels, inverters, mounting

Design decisions:
  - All discipline tables are project-scoped with project_id FK to bim.projects.
  - All discipline tables have room_id FK to bim.rooms for room-level granularity.
  - floor_id is denormalized per ADR-011 for query convenience.
  - design_run_id is a plain UUID column (nullable) in this phase. FK to
    bim.design_runs will be added in Phase 5 when that table is created.
  - electrical_circuit_loads is a pure junction table — no timestamps.
  - All other tables have set_updated_at triggers and TimestampMixin columns.
  - ON DELETE CASCADE for all FKs since discipline data is meaningless
    without its project/room/floor parent.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "004_discipline_runtime"
down_revision: Union[str, None] = "003_bim_core_chat"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================================================================
    # 1. Tables — bim.electrical_loads
    # =========================================================================
    # Per-room electrical loads. design_run_id is a plain UUID column
    # (nullable) until Phase 5 creates bim.design_runs.
    # =========================================================================
    op.create_table(
        "electrical_loads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("load_type", sa.VARCHAR(50), nullable=False),
        sa.Column("catalog_ref", sa.VARCHAR(100), nullable=True),
        sa.Column("quantity", sa.INTEGER, nullable=False,
                  server_default=sa.text("1")),
        sa.Column("source", sa.VARCHAR(50), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_electrical_loads_room_id", "electrical_loads",
                    ["room_id"], schema="bim")
    op.create_index("ix_bim_electrical_loads_project_id", "electrical_loads",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_electrical_loads_floor_id", "electrical_loads",
                    ["floor_id"], schema="bim")
    op.create_index("ix_bim_electrical_loads_design_run_id", "electrical_loads",
                    ["design_run_id"], schema="bim")

    # =========================================================================
    # 2. Tables — bim.electrical_circuits
    # =========================================================================
    # Grouped circuits. Each circuit aggregates one or more electrical loads
    # via the electrical_circuit_loads junction table.
    # =========================================================================
    op.create_table(
        "electrical_circuits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("circuit_label", sa.VARCHAR(100), nullable=False),
        sa.Column("circuit_type", sa.VARCHAR(50), nullable=False),
        sa.Column("breaker_amps", sa.INTEGER, nullable=False),
        sa.Column("cable_spec", sa.VARCHAR(100), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_electrical_circuits_room_id", "electrical_circuits",
                    ["room_id"], schema="bim")
    op.create_index("ix_bim_electrical_circuits_project_id", "electrical_circuits",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_electrical_circuits_floor_id", "electrical_circuits",
                    ["floor_id"], schema="bim")
    op.create_index("ix_bim_electrical_circuits_design_run_id", "electrical_circuits",
                    ["design_run_id"], schema="bim")

    # =========================================================================
    # 3. Tables — bim.electrical_circuit_loads
    # =========================================================================
    # Junction table: circuit ↔ load. No timestamps — pure many-to-many.
    # =========================================================================
    op.create_table(
        "electrical_circuit_loads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("circuit_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.electrical_circuits.id",
                                ondelete="CASCADE"),
                  nullable=False),
        sa.Column("load_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.electrical_loads.id",
                                ondelete="CASCADE"),
                  nullable=False),
        schema="bim",
    )
    op.create_index("ix_bim_electrical_circuit_loads_circuit_id",
                    "electrical_circuit_loads", ["circuit_id"], schema="bim")
    op.create_index("ix_bim_electrical_circuit_loads_load_id",
                    "electrical_circuit_loads", ["load_id"], schema="bim")
    op.create_unique_constraint(
        "uq_bim_electrical_circuit_loads",
        "electrical_circuit_loads",
        ["circuit_id", "load_id"],
        schema="bim",
    )

    # =========================================================================
    # 4. Tables — bim.plumbing_fixtures
    # =========================================================================
    # Per-room plumbing fixtures. Each fixture represents an endpoint in
    # the plumbing network (sink, toilet, shower, etc.).
    # =========================================================================
    op.create_table(
        "plumbing_fixtures",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("fixture_type", sa.VARCHAR(50), nullable=False),
        sa.Column("catalog_ref", sa.VARCHAR(100), nullable=True),
        sa.Column("quantity", sa.INTEGER, nullable=False,
                  server_default=sa.text("1")),
        sa.Column("source", sa.VARCHAR(50), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_plumbing_fixtures_room_id", "plumbing_fixtures",
                    ["room_id"], schema="bim")
    op.create_index("ix_bim_plumbing_fixtures_project_id", "plumbing_fixtures",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_plumbing_fixtures_floor_id", "plumbing_fixtures",
                    ["floor_id"], schema="bim")
    op.create_index("ix_bim_plumbing_fixtures_design_run_id", "plumbing_fixtures",
                    ["design_run_id"], schema="bim")

    # =========================================================================
    # 5. Tables — bim.plumbing_segments
    # =========================================================================
    # Pipe network edges. Each segment connects two points in the plumbing
    # network with a specific pipe material and diameter.
    # =========================================================================
    op.create_table(
        "plumbing_segments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("pipe_material", sa.VARCHAR(50), nullable=False),
        sa.Column("diameter_mm", sa.NUMERIC(6, 2), nullable=False),
        sa.Column("length_m", sa.NUMERIC(8, 2), nullable=False),
        sa.Column("segment_type", sa.VARCHAR(50), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_plumbing_segments_room_id", "plumbing_segments",
                    ["room_id"], schema="bim")
    op.create_index("ix_bim_plumbing_segments_project_id", "plumbing_segments",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_plumbing_segments_floor_id", "plumbing_segments",
                    ["floor_id"], schema="bim")
    op.create_index("ix_bim_plumbing_segments_design_run_id", "plumbing_segments",
                    ["design_run_id"], schema="bim")

    # =========================================================================
    # 6. Tables — bim.structural_elements
    # =========================================================================
    # Beams, columns, slabs, and other structural components within a room.
    # =========================================================================
    op.create_table(
        "structural_elements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("element_type", sa.VARCHAR(50), nullable=False),
        sa.Column("catalog_ref", sa.VARCHAR(100), nullable=True),
        sa.Column("quantity", sa.INTEGER, nullable=False,
                  server_default=sa.text("1")),
        sa.Column("source", sa.VARCHAR(50), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_structural_elements_room_id", "structural_elements",
                    ["room_id"], schema="bim")
    op.create_index("ix_bim_structural_elements_project_id", "structural_elements",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_structural_elements_floor_id", "structural_elements",
                    ["floor_id"], schema="bim")
    op.create_index("ix_bim_structural_elements_design_run_id", "structural_elements",
                    ["design_run_id"], schema="bim")

    # =========================================================================
    # 7. Tables — bim.solar_components
    # =========================================================================
    # Solar panels, inverters, mounting hardware, and other solar components.
    # =========================================================================
    op.create_table(
        "solar_components",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("component_type", sa.VARCHAR(50), nullable=False),
        sa.Column("catalog_ref", sa.VARCHAR(100), nullable=True),
        sa.Column("quantity", sa.INTEGER, nullable=False,
                  server_default=sa.text("1")),
        sa.Column("source", sa.VARCHAR(50), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_solar_components_room_id", "solar_components",
                    ["room_id"], schema="bim")
    op.create_index("ix_bim_solar_components_project_id", "solar_components",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_solar_components_floor_id", "solar_components",
                    ["floor_id"], schema="bim")
    op.create_index("ix_bim_solar_components_design_run_id", "solar_components",
                    ["design_run_id"], schema="bim")

    # =========================================================================
    # 8. Attach set_updated_at() triggers (function exists from Wave 0)
    # =========================================================================
    op.execute("""
        CREATE TRIGGER trg_electrical_loads_set_updated_at
            BEFORE UPDATE ON bim.electrical_loads
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_electrical_circuits_set_updated_at
            BEFORE UPDATE ON bim.electrical_circuits
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_plumbing_fixtures_set_updated_at
            BEFORE UPDATE ON bim.plumbing_fixtures
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_plumbing_segments_set_updated_at
            BEFORE UPDATE ON bim.plumbing_segments
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_structural_elements_set_updated_at
            BEFORE UPDATE ON bim.structural_elements
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_solar_components_set_updated_at
            BEFORE UPDATE ON bim.solar_components
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)

    # =========================================================================
    # 9. Comments
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.electrical_loads IS
        'Per-room electrical loads. Each row represents a single load entry '
        '(e.g. lighting, receptacle, appliance) within a room. design_run_id '
        'is a plain UUID column in this phase — FK to bim.design_runs will be '
        'added in Phase 5.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_loads.load_type IS
        'Type of electrical load: lighting, receptacle, appliance, hvac, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_loads.catalog_ref IS
        'Optional reference to a catalog entry code (bim.catalog_entries.code). '
        'Enables pricing and standardisation.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_loads.source IS
        'Origin of this load entry: manual, estimate, catalog, calculation.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.electrical_circuits IS
        'Grouped circuits. Each circuit aggregates one or more electrical loads '
        'via the electrical_circuit_loads junction table. breaker_amps and '
        'cable_spec define the circuit capacity and wiring requirement.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_circuits.circuit_label IS
        'Human-readable circuit label (e.g. L1, R2, K3).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_circuits.circuit_type IS
        'Circuit type: lighting, power, hvac, dedicated, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_circuits.breaker_amps IS
        'Breaker rating in amperes.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_circuits.cable_spec IS
        'Cable specification (e.g. THW 2.5mm², VCT 4mm²).';
    """)

    op.execute("""
        COMMENT ON TABLE bim.electrical_circuit_loads IS
        'Junction table linking circuits to loads. UK on (circuit_id, load_id) '
        'ensures a load is assigned to a circuit at most once.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.plumbing_fixtures IS
        'Per-room plumbing fixtures. Each fixture represents an endpoint in '
        'the plumbing network (sink, toilet, shower, washing machine, etc.). '
        'design_run_id is a plain UUID column in this phase.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_fixtures.fixture_type IS
        'Fixture type: sink, toilet, shower, bathtub, washing_machine, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_fixtures.source IS
        'Origin of this fixture entry: manual, estimate, catalog, calculation.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.plumbing_segments IS
        'Pipe network edges. Each segment connects two points in the plumbing '
        'network with a specific pipe material, diameter, and length. '
        'segment_type distinguishes supply, drainage, and vent lines.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_segments.pipe_material IS
        'Pipe material: PVC, PPR, copper, HDPE, galvanized_steel, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_segments.diameter_mm IS
        'Pipe inner/outer diameter in millimetres.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_segments.length_m IS
        'Pipe segment length in metres.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_segments.segment_type IS
        'Segment type: supply, drainage, vent.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.structural_elements IS
        'Beams, columns, slabs, and other structural components within a room. '
        'element_type categorises the structural member. catalog_ref optionally '
        'links to a catalog entry for standardised specs.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.structural_elements.element_type IS
        'Structural element type: beam, column, slab, footing, wall, brace.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.structural_elements.source IS
        'Origin of this element entry: manual, estimate, catalog, calculation.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.solar_components IS
        'Solar panels, inverters, mounting hardware, and other solar components. '
        'component_type categorises the equipment. catalog_ref optionally links '
        'to a catalog entry for standardised specs and pricing.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.solar_components.component_type IS
        'Component type: panel, inverter, mounting, cable, battery, charge_controller.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.solar_components.source IS
        'Origin of this component entry: manual, estimate, catalog, calculation.';
    """)


def downgrade() -> None:
    # =========================================================================
    # 1. Drop triggers (depend on tables — must exist before DROP TABLE)
    # =========================================================================
    op.execute(
        "DROP TRIGGER IF EXISTS trg_electrical_loads_set_updated_at "
        "ON bim.electrical_loads"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_electrical_circuits_set_updated_at "
        "ON bim.electrical_circuits"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_plumbing_fixtures_set_updated_at "
        "ON bim.plumbing_fixtures"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_plumbing_segments_set_updated_at "
        "ON bim.plumbing_segments"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_structural_elements_set_updated_at "
        "ON bim.structural_elements"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_solar_components_set_updated_at "
        "ON bim.solar_components"
    )

    # =========================================================================
    # 2. Drop tables in reverse dependency order
    # =========================================================================
    # electrical_circuit_loads → electrical_loads → electrical_circuits →
    # plumbing_segments → plumbing_fixtures → structural_elements →
    # solar_components
    op.drop_table("electrical_circuit_loads", schema="bim")
    op.drop_table("electrical_loads", schema="bim")
    op.drop_table("electrical_circuits", schema="bim")
    op.drop_table("plumbing_segments", schema="bim")
    op.drop_table("plumbing_fixtures", schema="bim")
    op.drop_table("structural_elements", schema="bim")
    op.drop_table("solar_components", schema="bim")

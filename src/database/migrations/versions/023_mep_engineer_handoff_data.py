"""Add source-traceable MEP calculation fields without rewriting legacy rows.

Revision ID: 023_mep_engineer_handoff
Revises: 022_design_run_spec_cascade
"""

from alembic import op
import json
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "023_mep_engineer_handoff"
down_revision = "022_design_run_spec_cascade"
branch_labels = None
depends_on = None


def _json_default() -> sa.TextClause:
    return sa.text("'{}'::jsonb")


def upgrade() -> None:
    # Existing profiles predate the engineer-handoff model. Merge only the MEP
    # sections so architecture/structural rules and profile identity remain intact.
    mep_profile_patch = {
        "electrical": {
            "voltage_ln": 230,
            "voltage_ll": 400,
            "default_phase_count": 1,
            "frequency_hz": 50,
            "power_factor": 0.85,
            "outlet_unit_load_va": 180,
            "lights_per_sqm": 0.15,
            "watt_per_point": 12,
            "max_lights_per_circuit": 10,
            "max_outlets_per_circuit": 8,
            "demand_factor_general": 0.8,
            "demand_factor_lighting": 1.0,
            "heater_power_kw": 3.5,
            "ev_charger_power_kw": 7.0,
            "phase_imbalance_limit_pct": 15.0,
            "conduit_material": "PVC",
            "wet_area_protection": "RCBO 30mA",
            "general_protection": "MCB",
            "meter_rating": "15(45)A",
            "default_panel_id": "LP-1",
            "branch_interrupting_capacity_ka": 6.0,
            "main_interrupting_capacity_ka": 10.0,
            "upstream_panel": "MDB",
            "panel_location": "INDOOR",
            "panel_mounting": "WALL MOUNTED",
            "grounding_system": "TN-C-S",
            "earth_bar": "50x6 mm copper earth bar at MDB",
            "earth_electrode": "Copper-clad rod 16 mm x 2.4 m",
            "earth_resistance_ohm": 5.0,
        },
        "sanitary": {
            "water_supply_pressure_min_kPa": 100,
            "sewer_type": "septic_tank_or_public",
            "demand_per_person_l_day": 200,
            "reserve_days": 1.0,
            "waste_diameter_mm": 50,
            "vent_diameter_mm": 50,
            "soil_diameter_mm": 100,
            "supply_diameter_mm": 20,
            "minimum_slope": "1:50",
            "pump_head_m": 20.0,
            "pump_efficiency": 0.70,
            "drain_material": "PVC",
            "vent_material": "PVC",
            "supply_material": "PPR",
            "sewer_destination": "septic_tank_or_public",
            "cleanout_required": True,
        },
    }
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = jsonb_set(
                    jsonb_set(
                        jsonb_set(
                            COALESCE(rules_json, '{}'::jsonb),
                            '{electrical}',
                            CAST(:patch AS jsonb)->'electrical'
                                || COALESCE(rules_json->'electrical', '{}'::jsonb),
                            true
                        ),
                        '{sanitary}',
                        CAST(:patch AS jsonb)->'sanitary'
                            || COALESCE(rules_json->'sanitary', '{}'::jsonb),
                        true
                    ),
                    '{_migration_023_rules_backup}',
                    COALESCE(rules_json, '{}'::jsonb),
                    true
                ),
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
            """
        ),
        {"patch": json.dumps(mep_profile_patch)},
    )

    with op.batch_alter_table("electrical_loads", schema="bim") as batch:
        batch.add_column(sa.Column("load_code", sa.String(50), nullable=True))
        batch.add_column(sa.Column("name", sa.String(255), nullable=True))
        batch.add_column(sa.Column("connected_load_w", sa.Numeric(12, 2), nullable=True))
        batch.add_column(sa.Column("connected_load_va", sa.Numeric(12, 2), nullable=True))
        batch.add_column(sa.Column("demand_factor", sa.Numeric(6, 4), nullable=True))
        batch.add_column(sa.Column("demand_load_va", sa.Numeric(12, 2), nullable=True))
        batch.add_column(sa.Column("voltage_v", sa.Numeric(8, 2), nullable=True))
        batch.add_column(sa.Column("phase", sa.String(10), nullable=True))
        batch.add_column(sa.Column("power_factor", sa.Numeric(5, 3), nullable=True))
        batch.add_column(sa.Column("is_dedicated", sa.Boolean(), nullable=False, server_default=sa.text("false")))
        batch.add_column(sa.Column("requires_rcd", sa.Boolean(), nullable=False, server_default=sa.text("false")))
        batch.add_column(sa.Column("source_status", sa.String(30), nullable=False, server_default="needs_data"))
        batch.add_column(sa.Column("properties", JSONB, nullable=False, server_default=_json_default()))

    with op.batch_alter_table("electrical_circuits", schema="bim") as batch:
        batch.add_column(sa.Column("panel_id", sa.String(50), nullable=True))
        batch.add_column(sa.Column("phase", sa.String(10), nullable=True))
        batch.add_column(sa.Column("poles", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("connected_load_va", sa.Numeric(12, 2), nullable=True))
        batch.add_column(sa.Column("demand_load_va", sa.Numeric(12, 2), nullable=True))
        batch.add_column(sa.Column("wire_size_mm2", sa.Numeric(8, 3), nullable=True))
        batch.add_column(sa.Column("ground_size_mm2", sa.Numeric(8, 3), nullable=True))
        batch.add_column(sa.Column("conduit_size_mm", sa.Numeric(8, 2), nullable=True))
        batch.add_column(sa.Column("conduit_fill_pct", sa.Numeric(7, 3), nullable=True))
        batch.add_column(sa.Column("conduit_within_limit", sa.Boolean(), nullable=True))
        batch.add_column(sa.Column("route_length_m", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("voltage_drop_pct", sa.Numeric(7, 3), nullable=True))
        batch.add_column(sa.Column("rcd_type", sa.String(50), nullable=True))
        batch.add_column(sa.Column("interrupting_capacity_ka", sa.Numeric(6, 2), nullable=True))
        batch.add_column(sa.Column("source_status", sa.String(30), nullable=False, server_default="needs_data"))
        batch.add_column(sa.Column("result_json", JSONB, nullable=False, server_default=_json_default()))

    with op.batch_alter_table("plumbing_fixtures", schema="bim") as batch:
        batch.add_column(sa.Column("fixture_code", sa.String(100), nullable=True))
        batch.add_column(sa.Column("wsfu", sa.Numeric(8, 2), nullable=True))
        batch.add_column(sa.Column("dfu", sa.Numeric(8, 2), nullable=True))
        batch.add_column(sa.Column("supply_size_mm", sa.Numeric(8, 2), nullable=True))
        batch.add_column(sa.Column("drain_size_mm", sa.Numeric(8, 2), nullable=True))
        batch.add_column(sa.Column("vent_size_mm", sa.Numeric(8, 2), nullable=True))
        batch.add_column(sa.Column("source_status", sa.String(30), nullable=False, server_default="needs_data"))
        batch.add_column(sa.Column("properties", JSONB, nullable=False, server_default=_json_default()))

    with op.batch_alter_table("plumbing_segments", schema="bim") as batch:
        batch.add_column(sa.Column("slope_percent", sa.Numeric(7, 3), nullable=True))
        batch.add_column(sa.Column("flow_basis", JSONB, nullable=False, server_default=_json_default()))
        batch.add_column(sa.Column("source_status", sa.String(30), nullable=False, server_default="needs_data"))
        batch.add_column(sa.Column("properties", JSONB, nullable=False, server_default=_json_default()))

    op.create_index("ix_bim_electrical_loads_run_room", "electrical_loads", ["design_run_id", "room_id"], schema="bim")
    op.create_index("ix_bim_electrical_circuits_run_panel", "electrical_circuits", ["design_run_id", "panel_id"], schema="bim")
    op.create_index("ix_bim_plumbing_fixtures_run_room", "plumbing_fixtures", ["design_run_id", "room_id"], schema="bim")
    op.create_index("ix_bim_plumbing_segments_run_room", "plumbing_segments", ["design_run_id", "room_id"], schema="bim")


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = rules_json->'_migration_023_rules_backup',
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
              AND rules_json ? '_migration_023_rules_backup'
            """
        )
    )
    op.drop_index("ix_bim_plumbing_segments_run_room", table_name="plumbing_segments", schema="bim")
    op.drop_index("ix_bim_plumbing_fixtures_run_room", table_name="plumbing_fixtures", schema="bim")
    op.drop_index("ix_bim_electrical_circuits_run_panel", table_name="electrical_circuits", schema="bim")
    op.drop_index("ix_bim_electrical_loads_run_room", table_name="electrical_loads", schema="bim")
    with op.batch_alter_table("plumbing_segments", schema="bim") as batch:
        for column in ("properties", "source_status", "flow_basis", "slope_percent"):
            batch.drop_column(column)
    with op.batch_alter_table("plumbing_fixtures", schema="bim") as batch:
        for column in ("properties", "source_status", "vent_size_mm", "drain_size_mm", "supply_size_mm", "dfu", "wsfu", "fixture_code"):
            batch.drop_column(column)
    with op.batch_alter_table("electrical_circuits", schema="bim") as batch:
        for column in ("result_json", "source_status", "interrupting_capacity_ka", "rcd_type", "voltage_drop_pct", "route_length_m", "conduit_within_limit", "conduit_fill_pct", "conduit_size_mm", "ground_size_mm2", "wire_size_mm2", "demand_load_va", "connected_load_va", "poles", "phase", "panel_id"):
            batch.drop_column(column)
    with op.batch_alter_table("electrical_loads", schema="bim") as batch:
        for column in ("properties", "source_status", "requires_rcd", "is_dedicated", "power_factor", "phase", "voltage_v", "demand_load_va", "demand_factor", "connected_load_va", "connected_load_w", "name", "load_code"):
            batch.drop_column(column)

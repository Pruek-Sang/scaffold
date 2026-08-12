"""Add calculator-owned preliminary structural rules to the active profile.

Revision ID: 028_structural_calculation_profile
Revises: 027_boq_catalog_selection_optional
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa


revision = "028_structural_calculation_profile"
down_revision = "027_boq_catalog_selection_optional"
branch_labels = None
depends_on = None


STRUCTURAL_RULES = {
    "profile_id": "TH_RESIDENTIAL_PRELIMINARY_STRUCTURAL/1",
    "reinforced_concrete_unit_weight_kn_m3": 24.0,
    "superimposed_dead_load_kn_m2": {
        "floor_finish": 1.0,
        "ceiling_mep": 0.5,
        "partition_allowance": 1.0,
    },
    "live_load_kn_m2": {
        "bedroom": 2.0,
        "living_room": 2.0,
        "bathroom": 2.0,
        "kitchen": 3.0,
        "balcony": 2.5,
        "stair": 3.0,
        "corridor": 3.0,
        "roof": 1.0,
        "parking": 2.5,
        "default": 2.0,
    },
    "load_combinations": {
        "strength_dead_only": {"dead_factor": 1.4, "live_factor": 0.0},
        "strength_dead_live": {"dead_factor": 1.2, "live_factor": 1.6},
    },
    "minimum_preliminary_column_count": 4,
    "column_count_method": "max_room_half_minimum",
    "soil_bearing_kpa_default": 80.0,
    "soil_test_required": True,
    "structural_system": "Reinforced Concrete (RC)",
    "concrete_grade_ksc": 240.0,
    "steel_grade": "SD40",
}


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = jsonb_set(
                    jsonb_set(
                        COALESCE(rules_json, '{}'::jsonb),
                        '{_migration_028_rules_backup}',
                        COALESCE(rules_json, '{}'::jsonb),
                        true
                    ),
                    '{structural}',
                    CAST(:structural_rules AS jsonb)
                        || COALESCE(rules_json->'structural', '{}'::jsonb),
                    true
                ),
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
            """
        ),
        {"structural_rules": json.dumps(STRUCTURAL_RULES)},
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = rules_json->'_migration_028_rules_backup',
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
              AND rules_json ? '_migration_028_rules_backup'
            """
        )
    )

"""Add diameter-specific sanitary slopes to the frozen standard profile.

Revision ID: 024_sanitary_slope_profile
Revises: 023_mep_engineer_handoff
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa


revision = "024_sanitary_slope_profile"
down_revision = "023_mep_engineer_handoff"
branch_labels = None
depends_on = None


SLOPE_BY_DIAMETER_MM = {
    "50": "1:50",
    "75": "1:100",
    "100": "1:100",
    "150": "1:100",
}


def upgrade() -> None:
    # Preserve profile-specific values: the project defaults only fill keys
    # that the profile does not already define.
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = jsonb_set(
                    jsonb_set(
                        COALESCE(rules_json, '{}'::jsonb),
                        '{_migration_024_rules_backup}',
                        COALESCE(rules_json, '{}'::jsonb),
                        true
                    ),
                    '{sanitary}',
                    jsonb_set(
                        COALESCE(rules_json->'sanitary', '{}'::jsonb),
                        '{slope_by_diameter_mm}',
                        CAST(:slope_map AS jsonb)
                            || COALESCE(
                                rules_json->'sanitary'->'slope_by_diameter_mm',
                                '{}'::jsonb
                            ),
                        true
                    ),
                    true
                ),
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
            """
        ),
        {"slope_map": json.dumps(SLOPE_BY_DIAMETER_MM)},
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = rules_json->'_migration_024_rules_backup',
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
              AND rules_json ? '_migration_024_rules_backup'
            """
        )
    )

"""Add a traceable residential branch-circuit derating design basis.

Revision ID: 026_ampacity_derating_profile
Revises: 025_brief_geometry_lineage
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa


revision = "026_ampacity_derating_profile"
down_revision = "025_brief_geometry_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    electrical_patch = {
        "ampacity_derating_factor": 1.0,
        "ampacity_derating_basis": (
            "reference ambient; one branch circuit per PVC conduit; "
            "engineer to replace for grouping or elevated temperature"
        ),
    }
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = jsonb_set(
                    jsonb_set(
                        COALESCE(rules_json, '{}'::jsonb),
                        '{electrical}',
                        CAST(:patch AS jsonb)
                            || COALESCE(rules_json->'electrical', '{}'::jsonb),
                        true
                    ),
                    '{_migration_026_rules_backup}',
                    COALESCE(rules_json, '{}'::jsonb),
                    true
                ),
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
            """
        ),
        {"patch": json.dumps(electrical_patch)},
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            """
            UPDATE bim.standard_profiles
            SET rules_json = rules_json->'_migration_026_rules_backup',
                updated_at = now()
            WHERE name = 'Thai Residential Building Standard 2026'
              AND version = '2026-v1'
              AND rules_json ? '_migration_026_rules_backup'
            """
        )
    )

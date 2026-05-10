"""
Add model runtime fields: is_latest on project_specs, status on assumptions, sign_offs table.

Revision ID: 010_model_runtime
Revises: 009_ops_security_runtime

Adds the foundation for Phase 8B Model Runtime:
  - is_latest BOOLEAN on bim.project_specs for spec version tracking
  - status VARCHAR(20) on bim.assumptions for lifecycle state machine
  - bim.sign_offs table for field-level engineer sign-off (Phase 18 stub)
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


revision: str = "010_model_runtime"
down_revision: Union[str, None] = "009_ops_security_runtime"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------
    # 1. Add is_latest to bim.project_specs
    # -------------------------------------------------------------------
    op.add_column(
        "project_specs",
        sa.Column(
            "is_latest",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        schema="bim",
    )

    # Backfill is_latest: only the highest version per project is latest
    op.execute("""
        UPDATE bim.project_specs AS ps
        SET is_latest = true
        WHERE ps.version = (
            SELECT MAX(ps2.version)
            FROM bim.project_specs ps2
            WHERE ps2.project_id = ps.project_id
        )
    """)
    # Set all non-max versions to false
    op.execute("""
        UPDATE bim.project_specs AS ps
        SET is_latest = false
        WHERE ps.version < (
            SELECT MAX(ps2.version)
            FROM bim.project_specs ps2
            WHERE ps2.project_id = ps.project_id
        )
    """)

    # -------------------------------------------------------------------
    # 2. Add status to bim.assumptions
    # -------------------------------------------------------------------
    op.add_column(
        "assumptions",
        sa.Column(
            "status",
            sa.String(20),
            server_default="unknown",
            nullable=False,
        ),
        schema="bim",
    )

    # -------------------------------------------------------------------
    # 3. Create bim.sign_offs table
    # -------------------------------------------------------------------
    op.create_table(
        "sign_offs",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "project_spec_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey(
                "bim.project_specs.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column("field_path", sa.Text(), nullable=False),
        sa.Column(
            "signed_by",
            PG_UUID(as_uuid=True),
            sa.ForeignKey(
                "admin.users.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "role_at_signing",
            sa.String(50),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "signed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "project_spec_id",
            "field_path",
            "role_at_signing",
            name="uq_bim_sign_offs_spec_field_role",
        ),
        schema="bim",
    )

    op.create_index(
        "ix_bim_sign_offs_spec_field",
        "sign_offs",
        ["project_spec_id", "field_path"],
        schema="bim",
    )


def downgrade() -> None:
    # Drop sign_offs table first (depends on project_specs)
    op.drop_index(
        "ix_bim_sign_offs_spec_field",
        table_name="sign_offs",
        schema="bim",
    )
    op.drop_table("sign_offs", schema="bim")

    # Drop status from assumptions
    op.drop_column("assumptions", "status", schema="bim")

    # Drop is_latest from project_specs
    op.drop_column("project_specs", "is_latest", schema="bim")

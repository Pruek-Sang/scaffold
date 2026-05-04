"""
Add TOTP fields to admin.users and admin.auth_sessions, create totp_recovery_codes

Revision ID: 008_auth_totp_fields
Revises: 007_price_source_meta
"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "008_auth_totp_fields"
down_revision: Union[str, None] = "007_price_source_meta"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -----------------------------------------------------------------------
    # 1. Add TOTP columns to admin.users
    # -----------------------------------------------------------------------
    op.add_column(
        "users",
        sa.Column("totp_secret", sa.TEXT, nullable=True),
        schema="admin",
    )
    op.add_column(
        "users",
        sa.Column(
            "totp_enabled",
            sa.BOOLEAN,
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema="admin",
    )
    op.add_column(
        "users",
        sa.Column("totp_verified_at", sa.TIMESTAMP(timezone=True), nullable=True),
        schema="admin",
    )
    op.execute(
        """
        COMMENT ON COLUMN admin.users.totp_secret IS
        'Encrypted TOTP secret (Fernet). NULL = not enrolled in TOTP.';
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN admin.users.totp_enabled IS
        'Whether TOTP 2FA is enforced for this user.';
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN admin.users.totp_verified_at IS
        'Timestamp of last successful TOTP verification during current session.';
        """
    )

    # -----------------------------------------------------------------------
    # 2. Create admin.totp_recovery_codes
    # -----------------------------------------------------------------------
    op.create_table(
        "totp_recovery_codes",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("code_hash", sa.TEXT, nullable=False),
        sa.Column("used_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        schema="admin",
    )
    op.execute(
        """
        COMMENT ON TABLE admin.totp_recovery_codes IS
        'One-time recovery codes for TOTP loss. code_hash is SHA-256. '
        'used_at NULL means unused.';
        """
    )

    # -----------------------------------------------------------------------
    # 3. Add 2FA columns to admin.auth_sessions (in-DB flag; Redis deferred)
    # -----------------------------------------------------------------------
    op.add_column(
        "auth_sessions",
        sa.Column(
            "is_2fa_verified",
            sa.BOOLEAN,
            nullable=False,
            server_default=sa.text("false"),
        ),
        schema="admin",
    )
    op.add_column(
        "auth_sessions",
        sa.Column(
            "twofactor_verified_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
        ),
        schema="admin",
    )
    op.execute(
        """
        COMMENT ON COLUMN admin.auth_sessions.is_2fa_verified IS
        'In-DB 2FA flag (TD-004: Redis deferred). True after successful TOTP.';
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN admin.auth_sessions.twofactor_verified_at IS
        'Timestamp of the 2FA verification for this session.';
        """
    )

    # -----------------------------------------------------------------------
    # 4. Add index on refresh_token_hash for fast session lookups
    # -----------------------------------------------------------------------
    op.create_index(
        "ix_admin_auth_sessions_refresh_token_hash",
        "auth_sessions",
        ["refresh_token_hash"],
        schema="admin",
    )

    # -----------------------------------------------------------------------
    # 4. Add updated_at trigger to totp_recovery_codes (no updated_at column)
    #    Note: totp_recovery_codes has no updated_at column, so no trigger needed.
    # -----------------------------------------------------------------------


def downgrade() -> None:
    # Reverse order of upgrade
    op.drop_index("ix_admin_auth_sessions_refresh_token_hash", table_name="auth_sessions", schema="admin")
    op.drop_column("auth_sessions", "twofactor_verified_at", schema="admin")
    op.drop_column("auth_sessions", "is_2fa_verified", schema="admin")
    op.drop_table("totp_recovery_codes", schema="admin")
    op.drop_column("users", "totp_verified_at", schema="admin")
    op.drop_column("users", "totp_enabled", schema="admin")
    op.drop_column("users", "totp_secret", schema="admin")

"""Allow floor-owned electrical facts without inventing a physical room.

Revision ID: 030_electrical_optional_room
Revises: 029_phase28h_provisional_catalog
DB_GAP_CONFIRMED: PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "030_electrical_optional_room"
down_revision = "029_phase28h_provisional_catalog"
branch_labels = None
depends_on = None

_TABLES = ("electrical_loads", "electrical_circuits", "electrical_device_placements")


def upgrade() -> None:
    for table in _TABLES:
        op.alter_column(table, "room_id", schema="bim",
                        existing_type=postgresql.UUID(as_uuid=True), nullable=True)


def downgrade() -> None:
    unresolved = {}
    for table in _TABLES:
        # These names are the fixed migration-owned tables, not external input.
        count = op.get_bind().execute(sa.text(
            f"SELECT count(*) FROM bim.{table} WHERE room_id IS NULL"
        )).scalar_one()
        if count:
            unresolved[table] = count
    if unresolved:
        raise RuntimeError(
            f"ELECTRICAL_ROOM_OWNERSHIP_REQUIRED: cannot restore NOT NULL while roomless facts remain: {unresolved}"
        )
    for table in _TABLES:
        op.alter_column(table, "room_id", schema="bim",
                        existing_type=postgresql.UUID(as_uuid=True), nullable=False)

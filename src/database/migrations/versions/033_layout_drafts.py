"""Keep an unfinished room layout apart from the active design revision."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "033_layout_drafts"
down_revision = "032_exports_run_batch_index"
branch_labels = None
depends_on = None


def _uuid(name: str, target: str | None = None, *, ondelete: str = "CASCADE", **kwargs) -> sa.Column:
    keys = [sa.ForeignKey(target, ondelete=ondelete)] if target else []
    return sa.Column(name, postgresql.UUID(as_uuid=True), *keys, **kwargs)


def _rooms_trigger(condition: str = "") -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_rooms_set_updated_at ON bim.rooms")
    op.execute(
        "CREATE TRIGGER trg_rooms_set_updated_at BEFORE UPDATE ON bim.rooms "
        f"FOR EACH ROW {condition} EXECUTE FUNCTION set_updated_at()")


def upgrade() -> None:
    op.create_table(
        "layout_drafts",
        _uuid("id", primary_key=True, server_default=sa.text("gen_random_uuid()")),
        _uuid("project_id", "bim.projects.id", nullable=False),
        _uuid("source_spec_id", "bim.project_specs.id", nullable=False),
        _uuid("source_run_id", nullable=False),
        _uuid("spec_id", "bim.project_specs.id", nullable=False, unique=True),
        _uuid("design_run_id", "bim.design_runs.id", ondelete="SET NULL", nullable=True),
        _uuid("draft_id", nullable=False),
        sa.Column("source_fingerprint", sa.String(64), nullable=False),
        sa.Column("source_state_sha256", sa.String(64), nullable=False),
        sa.Column("geometry", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("gate_status", sa.String(20), nullable=True),
        sa.Column("gates", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
        # One request on one unchanged source can only ever own one revision.
        sa.UniqueConstraint("source_spec_id", "draft_id", "source_state_sha256", name="uq_bim_layout_drafts_request"),
        sa.CheckConstraint(
            "status IN ('calculating', 'checking', 'held', 'superseded', 'promoted')",
            name="ck_bim_layout_drafts_status"),
        schema="bim",
    )
    op.create_index("ix_bim_layout_drafts_project_id", "layout_drafts", ["project_id"], schema="bim")
    # A source revision can be replaced by at most one promoted draft.
    op.create_index(
        "uq_bim_layout_drafts_promoted_source", "layout_drafts", ["source_spec_id"], unique=True, schema="bim",
        postgresql_where=sa.text("status = 'promoted'"))
    # Putting saved rows back is not an edit, so it must not change the time of the last edit.
    _rooms_trigger("WHEN (current_setting('scaffold.restoring_geometry', true) IS DISTINCT FROM 'on')")


def downgrade() -> None:
    _rooms_trigger()
    op.drop_table("layout_drafts", schema="bim")

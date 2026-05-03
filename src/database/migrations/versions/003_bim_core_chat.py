"""
Phase 3 — BIM Core + Chat (11 tables)
=======================================
Revision ID: 003_bim_core_chat
Revises: 002_catalog_price_reference

Creates (all in `bim` schema — schema already exists from Wave 0):

  1. bim.projects              — Root project entity
  2. bim.project_members       — Multi-user project access
  3. bim.project_specs         — Versioned source of truth (ADR-002)
  4. bim.assumptions           — Per-field assumptions (child of project_specs)
  5. bim.missing_inputs        — Missing field tracker (child of project_specs)
  6. bim.floors                — Floor hierarchy
  7. bim.rooms                 — Primary BIM unit (ADR-011)
  8. bim.room_elements         — Architectural elements
  9. bim.conversations         — Chat sessions
  10. bim.messages              — Chat messages (NOT source of truth per ADR-002)
  11. bim.message_attachments   — File references

Also attaches set_updated_at() triggers on bim.projects and bim.rooms
(function already exists from Wave 0).

Design decisions (ADR-002, ADR-011, ADR-012):
  - bim.project_specs is the versioned source of truth. Assumptions and
    missing_inputs are child tables documenting design decisions and gaps.
  - bim.messages are NOT the source of truth (ADR-002). Messages are ephemeral
    chat logs. Structured BIM data lives in bim.project_specs.
  - bim.rooms has both floor_id FK (hierarchy) and project_id FK (direct access)
    for query flexibility (ADR-011).
  - bim.projects uses ON DELETE RESTRICT for owner_id — do not silently delete
    a user who owns projects.
  - bim.conversations uses ON DELETE CASCADE for project_id — chat is
    meaningless without its project.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "003_bim_core_chat"
down_revision: Union[str, None] = "002_catalog_price_reference"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================================================================
    # 1. Tables — bim.projects
    # =========================================================================
    # Root entity for all project-scoped data.
    # owner_id FK → admin.users ON DELETE RESTRICT (prevent silent deletion
    # of a user who owns projects).
    # =========================================================================
    op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("admin.users.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("code", sa.VARCHAR(50), nullable=False),
        sa.Column("name", sa.VARCHAR(255), nullable=False),
        sa.Column("status", sa.VARCHAR(20), nullable=False,
                  server_default=sa.text("'draft'")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_projects_code", "projects",
                    ["code"], unique=True, schema="bim")
    op.create_index("ix_bim_projects_owner_id", "projects",
                    ["owner_id"], schema="bim")

    # =========================================================================
    # 2. Tables — bim.project_members
    # =========================================================================
    # Multi-user project access. UK on (project_id, user_id).
    # =========================================================================
    op.create_table(
        "project_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("admin.users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("role", sa.VARCHAR(50), nullable=False,
                  server_default=sa.text("'viewer'")),
        sa.Column("joined_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_project_members_project_id", "project_members",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_project_members_user_id", "project_members",
                    ["user_id"], schema="bim")
    op.create_unique_constraint(
        "uq_bim_project_members_project_user",
        "project_members",
        ["project_id", "user_id"],
        schema="bim",
    )

    # =========================================================================
    # 3. Tables — bim.project_specs
    # =========================================================================
    # Versioned source of truth per ADR-002. Each version is a snapshot of
    # the structured BIM specification for a project.
    # =========================================================================
    op.create_table(
        "project_specs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("version", sa.INTEGER, nullable=False),
        sa.Column("status", sa.VARCHAR(20), nullable=False,
                  server_default=sa.text("'draft'")),
        sa.Column("spec_json", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("source_type", sa.VARCHAR(50), nullable=True),
        sa.Column("source_message_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_project_specs_project_id", "project_specs",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_project_specs_created_by", "project_specs",
                    ["created_by"], schema="bim")
    op.create_unique_constraint(
        "uq_bim_project_specs_project_version",
        "project_specs",
        ["project_id", "version"],
        schema="bim",
    )

    # =========================================================================
    # 4. Tables — bim.assumptions
    # =========================================================================
    # Per-field assumptions documenting design decisions (child of project_specs).
    # =========================================================================
    op.create_table(
        "assumptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_spec_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("field_path", sa.TEXT, nullable=False),
        sa.Column("assumption_text", sa.TEXT, nullable=False),
        sa.Column("confidence", sa.NUMERIC(3, 2), nullable=True),
        sa.Column("source", sa.VARCHAR(50), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_assumptions_project_spec_id", "assumptions",
                    ["project_spec_id"], schema="bim")

    # =========================================================================
    # 5. Tables — bim.missing_inputs
    # =========================================================================
    # Missing field tracker (child of project_specs). Records fields that
    # could not be resolved and why.
    # =========================================================================
    op.create_table(
        "missing_inputs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_spec_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("field_path", sa.TEXT, nullable=False),
        sa.Column("reason", sa.TEXT, nullable=False),
        sa.Column("severity", sa.VARCHAR(20), nullable=False,
                  server_default=sa.text("'warning'")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_missing_inputs_project_spec_id", "missing_inputs",
                    ["project_spec_id"], schema="bim")

    # =========================================================================
    # 6. Tables — bim.floors
    # =========================================================================
    # Floor hierarchy within a project. UK on (project_id, floor_number).
    # =========================================================================
    op.create_table(
        "floors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_number", sa.INTEGER, nullable=False),
        sa.Column("name", sa.VARCHAR(100), nullable=False),
        sa.Column("area_sqm", sa.NUMERIC(10, 2), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_floors_project_id", "floors",
                    ["project_id"], schema="bim")
    op.create_unique_constraint(
        "uq_bim_floors_project_floor_number",
        "floors",
        ["project_id", "floor_number"],
        schema="bim",
    )

    # =========================================================================
    # 7. Tables — bim.rooms
    # =========================================================================
    # Primary BIM unit (ADR-011). Has both floor_id FK (hierarchy) and
    # project_id FK (direct access) for query flexibility.
    # =========================================================================
    op.create_table(
        "rooms",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_code", sa.VARCHAR(50), nullable=False),
        sa.Column("name", sa.VARCHAR(255), nullable=False),
        sa.Column("room_type", sa.VARCHAR(50), nullable=False),
        sa.Column("area_sqm", sa.NUMERIC(10, 2), nullable=True),
        sa.Column("width_m", sa.NUMERIC(6, 2), nullable=True),
        sa.Column("length_m", sa.NUMERIC(6, 2), nullable=True),
        sa.Column("sort_order", sa.INTEGER, nullable=False,
                  server_default=sa.text("0")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_rooms_floor_id_room_code", "rooms",
                    ["floor_id", "room_code"], schema="bim")
    op.create_index("ix_bim_rooms_project_id", "rooms",
                    ["project_id"], schema="bim")
    op.create_index("ix_bim_rooms_floor_id", "rooms",
                    ["floor_id"], schema="bim")

    # =========================================================================
    # 8. Tables — bim.room_elements
    # =========================================================================
    # Architectural/engineering elements within a room.
    # ON DELETE CASCADE from rooms — elements are meaningless without their room.
    # =========================================================================
    op.create_table(
        "room_elements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("element_type", sa.VARCHAR(50), nullable=False),
        sa.Column("catalog_ref", sa.VARCHAR(100), nullable=True),
        sa.Column("quantity", sa.INTEGER, nullable=False,
                  server_default=sa.text("1")),
        schema="bim",
    )
    op.create_index("ix_bim_room_elements_room_id", "room_elements",
                    ["room_id"], schema="bim")
    op.create_index("ix_bim_room_elements_element_type", "room_elements",
                    ["element_type"], schema="bim")

    # =========================================================================
    # 9. Tables — bim.conversations
    # =========================================================================
    # Chat sessions scoped to a project. UK on (project_id, conversation_no).
    # =========================================================================
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("conversation_no", sa.INTEGER, nullable=False),
        sa.Column("title", sa.VARCHAR(255), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_conversations_project_id", "conversations",
                    ["project_id"], schema="bim")
    op.create_unique_constraint(
        "uq_bim_conversations_project_number",
        "conversations",
        ["project_id", "conversation_no"],
        schema="bim",
    )

    # =========================================================================
    # 10. Tables — bim.messages
    # =========================================================================
    # Chat messages. NOT the source of truth per ADR-002 — they are ephemeral
    # chat logs. Structured BIM data lives in bim.project_specs.
    # =========================================================================
    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.conversations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("role", sa.VARCHAR(20), nullable=False),
        sa.Column("content", sa.TEXT, nullable=False),
        sa.Column("metadata", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_messages_conversation_id", "messages",
                    ["conversation_id"], schema="bim")
    op.create_index("ix_bim_messages_author_id", "messages",
                    ["author_id"], schema="bim")

    # =========================================================================
    # 11. Tables — bim.message_attachments
    # =========================================================================
    # File references attached to a chat message.
    # ON DELETE CASCADE from messages — attachments are meaningless without
    # their parent message.
    # =========================================================================
    op.create_table(
        "message_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.messages.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("file_name", sa.VARCHAR(255), nullable=False),
        sa.Column("file_path", sa.TEXT, nullable=False),
        sa.Column("content_type", sa.VARCHAR(100), nullable=True),
        sa.Column("file_size_bytes", sa.BIGINT, nullable=True),
        schema="bim",
    )
    op.create_index("ix_bim_message_attachments_message_id", "message_attachments",
                    ["message_id"], schema="bim")

    # =========================================================================
    # 12. Attach set_updated_at() triggers (function exists from Wave 0)
    # =========================================================================
    op.execute("""
        CREATE TRIGGER trg_projects_set_updated_at
            BEFORE UPDATE ON bim.projects
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_rooms_set_updated_at
            BEFORE UPDATE ON bim.rooms
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)

    # =========================================================================
    # 13. Comments
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.projects IS
        'Root project entity. All project-scoped data (floors, rooms, specs, chat) '
        'belongs to a project. owner_id FK uses ON DELETE RESTRICT to prevent '
        'silent deletion of a user who owns projects.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.projects.code IS
        'Unique project code used for display and reference.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.projects.status IS
        'Project lifecycle status: draft, active, completed, archived.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.project_members IS
        'Multi-user project access. UK on (project_id, user_id) ensures a user '
        'can have only one role per project. ON DELETE CASCADE on both FKs '
        'since membership is meaningless when either parent is removed.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_members.role IS
        'Project-scoped role: owner, editor, viewer.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.project_specs IS
        'Versioned source of truth per ADR-002. Each version is a complete '
        'snapshot of the structured BIM specification for a project at a point '
        'in time. source_message_id optionally links back to the chat message '
        'that triggered this spec version.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_specs.version IS
        'Monotonically increasing version number per project.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_specs.spec_json IS
        'Complete BIM specification as JSONB. Structure follows the BIM data model '
        'defined in the application layer. This is the canonical source of truth.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_specs.source_type IS
        'Origin of this spec version: chat, manual, api, import.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_specs.source_message_id IS
        'Optional reference to the chat message that triggered this spec version. '
        'Enables traceability from conversation back to structured data.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.assumptions IS
        'Per-field assumptions documenting design decisions. Child of project_specs. '
        'Tracks confidence and source for each assumption.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.assumptions.field_path IS
        'JSON path within spec_json identifying the field this assumption applies to.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.assumptions.confidence IS
        'Confidence score 0.00 to 1.00. NULL means unrated.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.missing_inputs IS
        'Missing field tracker. Child of project_specs. Records fields that could '
        'not be resolved and why. Severity determines whether the gap blocks design.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.missing_inputs.severity IS
        'Severity level: error (blocks design run), warning (allows run with gap), '
        'info (informational only).';
    """)

    op.execute("""
        COMMENT ON TABLE bim.floors IS
        'Floor hierarchy within a project. UK on (project_id, floor_number) ensures '
        'one floor per number per project. area_sqm is the total floor area.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.floors.floor_number IS
        'Floor number (e.g. 0 = ground, 1 = first floor, -1 = basement).';
    """)

    op.execute("""
        COMMENT ON TABLE bim.rooms IS
        'Primary BIM unit per ADR-011. Has both floor_id FK (hierarchy) and '
        'project_id FK (direct access) for query flexibility.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.rooms.room_code IS
        'Room identifier (e.g. R-001, BED-01). Unique within a floor.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.rooms.room_type IS
        'Room type classification: bedroom, bathroom, kitchen, living, hallway, storage, utility.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.rooms.sort_order IS
        'Display order within a floor. Lower values appear first.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.room_elements IS
        'Architectural/engineering elements within a room. element_type categorizes '
        'the element (e.g. wall, window, door, outlet). catalog_ref optionally links '
        'to a catalog entry for standardized specs.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.room_elements.element_type IS
        'Element type: wall, window, door, outlet, switch, pipe, duct, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.room_elements.catalog_ref IS
        'Optional reference to a catalog entry code (bim.catalog_entries.code). '
        'Enables pricing and standardisation.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.conversations IS
        'Chat sessions scoped to a project. UK on (project_id, conversation_no) '
        'ensures sequential numbering per project. ON DELETE CASCADE — chat is '
        'meaningless without its project.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.conversations.conversation_no IS
        'Sequential conversation number within a project (1, 2, 3...).';
    """)

    op.execute("""
        COMMENT ON TABLE bim.messages IS
        'Chat messages. NOT the source of truth per ADR-002 — they are ephemeral '
        'chat logs. Structured BIM data lives in bim.project_specs. Messages '
        'are retained for audit and traceability.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.messages.role IS
        'Message author role: user, assistant, system.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.messages.metadata IS
        'Arbitrary JSONB metadata for extensibility (e.g. token count, model name).';
    """)

    op.execute("""
        COMMENT ON TABLE bim.message_attachments IS
        'File references attached to a chat message. Stores file metadata for '
        'download and display. ON DELETE CASCADE — attachments are meaningless '
        'without their parent message.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.message_attachments.content_type IS
        'MIME type of the attached file (e.g. image/png, application/pdf).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.message_attachments.file_size_bytes IS
        'File size in bytes. Used for display and quota enforcement.';
    """)


def downgrade() -> None:
    # =========================================================================
    # 1. Drop triggers (depend on tables — must exist before DROP TABLE)
    # =========================================================================
    op.execute("DROP TRIGGER IF EXISTS trg_projects_set_updated_at ON bim.projects")
    op.execute("DROP TRIGGER IF EXISTS trg_rooms_set_updated_at ON bim.rooms")

    # =========================================================================
    # 2. Drop tables in reverse dependency order
    # =========================================================================
    # message_attachments → messages → conversations → room_elements →
    # rooms → floors → missing_inputs → assumptions → project_specs →
    # project_members → projects
    op.drop_table("message_attachments", schema="bim")
    op.drop_table("messages", schema="bim")
    op.drop_table("conversations", schema="bim")
    op.drop_table("room_elements", schema="bim")
    op.drop_table("rooms", schema="bim")
    op.drop_table("floors", schema="bim")
    op.drop_table("missing_inputs", schema="bim")
    op.drop_table("assumptions", schema="bim")
    op.drop_table("project_specs", schema="bim")
    op.drop_table("project_members", schema="bim")
    op.drop_table("projects", schema="bim")

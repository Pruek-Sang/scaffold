"""
Phase 6 — Drawing/Export/Files + Admin Security (7 tables)
===========================================================
Revision ID: 006_drawing_export_files
Revises: 005_run_results_boq

Creates (5 tables in `bim` schema):

  1. bim.drawing_layers        — Layer definitions per project
  2. bim.drawing_objects        — 2D geometry per design run (ADR-005, ADR-004)
  3. bim.project_files          — File metadata
  4. bim.exports                — Exported output records per design run
  5. bim.document_chunks        — RAG document chunks with embedding

Creates (2 tables in `admin` schema):

  6. admin.security_events      — Login failures, suspicious activity
  7. admin.user_consents        — Disclaimer/ToS acceptance

Design decisions:
  - drawing_objects uses polymorphic source_table/source_id for traceability
    (ADR-004, ADR-012).
  - exports stores export_metadata as JSONB; DB column is "metadata", ORM
    uses export_metadata to avoid Python reserved word.
  - document_chunks stores embedding as TEXT (not pgvector VECTOR) since
    pgvector may not be installed. A future migration will upgrade the type
    when pgvector is available.
  - security_events and user_consents live in the admin schema alongside
    admin.users, admin.roles, etc.
  - security_events.event_metadata uses DB column "metadata" (ORM name:
    event_metadata) to avoid collision with SQLAlchemy reserved word.
  - user_consents.content_snapshot likewise uses DB column "metadata" (ORM
    name: content_snapshot). Actually content_snapshot is not metadata in DB;
    only the three tables with a JSONB column literally named "metadata" in
    the DB use the xxx_metadata pattern.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "006_drawing_export_files"
down_revision: Union[str, None] = "005_run_results_boq"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================================================================
    # 1. Tables — bim.drawing_layers
    # =========================================================================
    # Layer definitions per project. Each project defines its own set of
    # drawing layers with color, linetype, and sort order.
    # =========================================================================
    op.create_table(
        "drawing_layers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("layer_name", sa.VARCHAR(100), nullable=False),
        sa.Column("color", sa.VARCHAR(20), nullable=False,
                  server_default=sa.text("'#000000'")),
        sa.Column("linetype", sa.VARCHAR(20), nullable=False,
                  server_default=sa.text("'continuous'")),
        sa.Column("sort_order", sa.INTEGER, nullable=False,
                  server_default=sa.text("0")),
        schema="bim",
    )
    op.create_index(
        "ix_bim_drawing_layers_project_id", "drawing_layers",
        ["project_id"], schema="bim",
    )

    # =========================================================================
    # 2. Tables — bim.drawing_objects
    # =========================================================================
    # 2D geometry per design run (ADR-005, ADR-004). Each row stores a single
    # 2D geometry element produced during a design run. source_table/source_id
    # provide polymorphic trace back to the discipline row that generated
    # this geometry.
    # =========================================================================
    op.create_table(
        "drawing_objects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("geometry_type", sa.VARCHAR(50), nullable=False),
        sa.Column("source_table", sa.VARCHAR(50), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("geometry", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("properties", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("layer_name", sa.VARCHAR(100), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_drawing_objects_design_run_id", "drawing_objects",
        ["design_run_id"], schema="bim",
    )
    op.create_index(
        "ix_bim_drawing_objects_source_table_source_id", "drawing_objects",
        ["source_table", "source_id"], schema="bim",
    )

    # =========================================================================
    # 3. Tables — bim.project_files
    # =========================================================================
    # File metadata for project-scoped files (uploaded documents, images,
    # reference files, etc.). Large file content is stored externally (S3,
    # local filesystem) with the storage_key pointing to the external path.
    # =========================================================================
    op.create_table(
        "project_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("file_name", sa.VARCHAR(255), nullable=False),
        sa.Column("file_path", sa.TEXT, nullable=False),
        sa.Column("content_type", sa.VARCHAR(100), nullable=True),
        sa.Column("file_size_bytes", sa.BIGINT, nullable=True),
        sa.Column("storage_key", sa.VARCHAR(500), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_project_files_project_id", "project_files",
        ["project_id"], schema="bim",
    )

    # =========================================================================
    # 4. Tables — bim.exports
    # =========================================================================
    # Exported output records per design run. Each row tracks a single export
    # of design results in a specific format (DXF, PDF, JSON, etc.). The DB
    # column "metadata" stores export-level JSON metadata; the ORM uses
    # export_metadata to avoid collisions with Python's reserved `metadata`.
    # =========================================================================
    op.create_table(
        "exports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("format", sa.VARCHAR(20), nullable=False),
        sa.Column("file_path", sa.TEXT, nullable=False),
        sa.Column("file_size_bytes", sa.BIGINT, nullable=True),
        sa.Column("metadata", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("exported_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_exports_design_run_id", "exports",
        ["design_run_id"], schema="bim",
    )

    # =========================================================================
    # 5. Tables — bim.document_chunks
    # =========================================================================
    # RAG document chunks with embedding. Stores chunked text content from
    # project documents, along with an embedding vector for similarity search.
    # The embedding column uses TEXT type because the pgvector extension may
    # not be installed. A future migration will upgrade this to VECTOR(384)
    # (or the appropriate dimension) when pgvector is available.
    # The DB column "metadata" stores chunk-level metadata; the ORM uses
    # chunk_metadata to avoid reserved word collision.
    # =========================================================================
    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("chunk_text", sa.TEXT, nullable=False),
        sa.Column("embedding", sa.TEXT, nullable=True,
                  comment="Placeholder TEXT until pgvector extension is "
                          "installed. Future migration will upgrade to "
                          "VECTOR(384) for similarity search."),
        sa.Column("metadata", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_document_chunks_project_id", "document_chunks",
        ["project_id"], schema="bim",
    )

    # =========================================================================
    # 6. Tables — admin.security_events
    # =========================================================================
    # Login failures, suspicious activity, and other security-relevant events.
    # ip_address uses INET type for network-aware storage.
    # The DB column "metadata" stores event-level JSON; the ORM uses
    # event_metadata to avoid Python reserved word collision.
    # =========================================================================
    op.create_table(
        "security_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("admin.users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("event_type", sa.VARCHAR(50), nullable=False),
        sa.Column("metadata", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("ip_address", postgresql.INET, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="admin",
    )
    op.create_index(
        "ix_admin_security_events_user_id", "security_events",
        ["user_id"], schema="admin",
    )
    op.create_index(
        "ix_admin_security_events_event_type", "security_events",
        ["event_type"], schema="admin",
    )

    # =========================================================================
    # 7. Tables — admin.user_consents
    # =========================================================================
    # Disclaimer/ToS acceptance records. Each row captures a user's acceptance
    # of a specific consent_type (e.g. 'terms_of_service', 'disclaimer') at a
    # particular version. content_snapshot stores the full text/snapshot at
    # the time of acceptance for audit trail.
    # =========================================================================
    op.create_table(
        "user_consents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("admin.users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("consent_type", sa.VARCHAR(50), nullable=False),
        sa.Column("version", sa.VARCHAR(20), nullable=False),
        sa.Column("content_snapshot", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("accepted_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="admin",
    )
    op.create_index(
        "ix_admin_user_consents_user_id", "user_consents",
        ["user_id"], schema="admin",
    )
    op.create_index(
        "ix_admin_user_consents_consent_type", "user_consents",
        ["consent_type"], schema="admin",
    )

    # =========================================================================
    # 8. Comments — bim.drawing_layers
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.drawing_layers IS
        'Layer definitions per project. Each project defines its own set of '
        'drawing layers with color, linetype, and sort order.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_layers.layer_name IS
        'Name of the drawing layer (e.g. walls, electrical, plumbing).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_layers.color IS
        'Hex color code for the layer (e.g. #FF0000 for red).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_layers.linetype IS
        'Line type: continuous, dashed, dotted, dashdot, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_layers.sort_order IS
        'Z-order for layer rendering. Lower values render first (bottom).';
    """)

    # =========================================================================
    # 9. Comments — bim.drawing_objects
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.drawing_objects IS
        '2D geometry per design run (ADR-005, ADR-004). Each row stores a '
        'single 2D geometry element with polymorphic trace via '
        'source_table/source_id.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_objects.geometry_type IS
        'Geometry primitive type: line, rect, circle, polyline, text, path, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_objects.source_table IS
        'Polymorphic source table name (app allow-list: electrical_loads, '
        'electrical_circuits, plumbing_fixtures, plumbing_segments, '
        'structural_elements, solar_components, calc_results, boq_items).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_objects.source_id IS
        'Polymorphic source row UUID in the table named by source_table.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_objects.geometry IS
        'Geometry data as JSONB (e.g. coordinates, dimensions, rotation).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_objects.properties IS
        'Additional display properties (e.g. fill_color, stroke_width, opacity).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.drawing_objects.layer_name IS
        'Optional reference to a drawing layer name. NULL if no layer assigned.';
    """)

    # =========================================================================
    # 10. Comments — bim.project_files
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.project_files IS
        'File metadata for project-scoped files. Large file content is stored '
        'externally (S3, local filesystem) with storage_key pointing to the '
        'external path.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_files.content_type IS
        'MIME type of the file (e.g. application/pdf, image/png).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_files.file_size_bytes IS
        'File size in bytes. NULL if size is unknown or not computed.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.project_files.storage_key IS
        'External storage key (S3 key, filesystem path) for retrieving '
        'the file content. NULL if content is stored in file_path directly.';
    """)

    # =========================================================================
    # 11. Comments — bim.exports
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.exports IS
        'Exported output records per design run. Each row tracks a single '
        'export of design results in a specific format (DXF, PDF, JSON, etc.).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.exports.format IS
        'Export format: dxf, pdf, json, svg, csv, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.exports.file_path IS
        'Local or remote path to the exported file.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.exports.file_size_bytes IS
        'Exported file size in bytes. NULL if not computed.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.exports.metadata IS
        'Export-level metadata (e.g. export options, scale, paper size).';
    """)

    # =========================================================================
    # 12. Comments — bim.document_chunks
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.document_chunks IS
        'RAG document chunks with embedding. Stores chunked text content from '
        'project documents with an embedding vector for similarity search.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.document_chunks.chunk_text IS
        'Text content of the document chunk.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.document_chunks.embedding IS
        'Placeholder TEXT column. Will be upgraded to VECTOR(384) when '
        'pgvector extension is installed.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.document_chunks.metadata IS
        'Chunk-level metadata (e.g. source document, page number, heading).';
    """)

    # =========================================================================
    # 13. Comments — admin.security_events
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE admin.security_events IS
        'Login failures, suspicious activity, and other security-relevant '
        'events. ip_address uses INET type for network-aware storage.';
    """)
    op.execute("""
        COMMENT ON COLUMN admin.security_events.event_type IS
        'Event type: login_failure, suspicious_ip, brute_force_detected, '
        'password_reset_request, account_locked, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN admin.security_events.metadata IS
        'Event-level metadata (e.g. failure reason, attempted username, '
        'user agent, geo-location).';
    """)
    op.execute("""
        COMMENT ON COLUMN admin.security_events.ip_address IS
        'Source IP address of the event (INET type for network-aware storage).';
    """)

    # =========================================================================
    # 14. Comments — admin.user_consents
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE admin.user_consents IS
        'Disclaimer/ToS acceptance records. Each row captures a user''s '
        'acceptance of a specific consent_type at a particular version.';
    """)
    op.execute("""
        COMMENT ON COLUMN admin.user_consents.consent_type IS
        'Consent type: terms_of_service, disclaimer, privacy_policy, '
        'data_processing, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN admin.user_consents.version IS
        'Version of the consent document that was accepted.';
    """)
    op.execute("""
        COMMENT ON COLUMN admin.user_consents.content_snapshot IS
        'Full content/snapshot of the consent document at the time of '
        'acceptance for audit trail.';
    """)


def downgrade() -> None:
    # =========================================================================
    # 1. Drop tables in reverse dependency order (bim then admin)
    # =========================================================================
    # bim: drawing_objects → drawing_layers → exports → document_chunks →
    #      project_files
    # admin: user_consents → security_events
    # =========================================================================
    op.drop_table("drawing_objects", schema="bim")
    op.drop_table("drawing_layers", schema="bim")
    op.drop_table("exports", schema="bim")
    op.drop_table("document_chunks", schema="bim")
    op.drop_table("project_files", schema="bim")

    op.drop_table("user_consents", schema="admin")
    op.drop_table("security_events", schema="admin")

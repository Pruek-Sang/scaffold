"""Add curated RAG source and pgvector chunk tables.

Revision ID: 014_rag_pgvector
Revises: 013_brief_mapping_catalog
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


revision: str = "014_rag_pgvector"
down_revision: Union[str, None] = "013_brief_mapping_catalog"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "rag_sources",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("source_key", sa.String(160), nullable=False, unique=True),
        sa.Column("source_path", sa.Text(), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("discipline", sa.String(50), nullable=True),
        sa.Column("review_status", sa.String(30), nullable=False, server_default="curated"),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column(
            "metadata",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "review_status IN ('curated', 'draft', 'deprecated')",
            name="ck_bim_rag_sources_review_status",
        ),
        schema="bim",
    )
    op.create_index(
        "ix_bim_rag_sources_type_active",
        "rag_sources",
        ["source_type", "is_active"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_rag_sources_discipline",
        "rag_sources",
        ["discipline"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_rag_sources_metadata_gin",
        "rag_sources",
        ["metadata"],
        schema="bim",
        postgresql_using="gin",
    )

    op.create_table(
        "rag_chunks",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.rag_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_key", sa.String(190), nullable=False, unique=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding", sa.Text(), nullable=True),
        sa.Column("embedding_model", sa.String(100), nullable=True),
        sa.Column("embedding_dim", sa.Integer(), nullable=True),
        sa.Column(
            "metadata",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "source_id",
            "chunk_index",
            name="uq_bim_rag_chunks_source_index",
        ),
        schema="bim",
    )
    op.execute(
        "ALTER TABLE bim.rag_chunks ALTER COLUMN embedding TYPE vector(768) "
        "USING NULL::vector"
    )
    op.create_index(
        "ix_bim_rag_chunks_source",
        "rag_chunks",
        ["source_id"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_rag_chunks_metadata_gin",
        "rag_chunks",
        ["metadata"],
        schema="bim",
        postgresql_using="gin",
    )
    op.create_index(
        "ix_bim_rag_chunks_content_hash",
        "rag_chunks",
        ["content_hash"],
        schema="bim",
    )

    op.create_table(
        "rag_retrieval_log",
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
            sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "project_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(80), nullable=True),
        sa.Column("top_k", sa.Integer(), nullable=False, server_default="5"),
        sa.Column(
            "filters",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "retrieved_chunks",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        schema="bim",
    )
    op.create_index(
        "ix_bim_rag_retrieval_log_project_created",
        "rag_retrieval_log",
        ["project_id", "created_at"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_rag_retrieval_log_user_created",
        "rag_retrieval_log",
        ["user_id", "created_at"],
        schema="bim",
    )

    op.execute(
        """
        COMMENT ON TABLE bim.rag_sources IS
        'Curated SCAFFOLD knowledge sources allowed for RAG retrieval.';

        COMMENT ON TABLE bim.rag_chunks IS
        'Chunked curated knowledge with pgvector embeddings for retrieval.';

        COMMENT ON COLUMN bim.rag_chunks.embedding IS
        'Google Gemini embedding vector. Current locked dimension is 768.';

        COMMENT ON TABLE bim.rag_retrieval_log IS
        'Audit log of RAG retrievals used by brief/AI backend flows.';
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_bim_rag_retrieval_log_user_created",
        table_name="rag_retrieval_log",
        schema="bim",
    )
    op.drop_index(
        "ix_bim_rag_retrieval_log_project_created",
        table_name="rag_retrieval_log",
        schema="bim",
    )
    op.drop_table("rag_retrieval_log", schema="bim")
    op.drop_index("ix_bim_rag_chunks_content_hash", table_name="rag_chunks", schema="bim")
    op.drop_index("ix_bim_rag_chunks_metadata_gin", table_name="rag_chunks", schema="bim")
    op.drop_index("ix_bim_rag_chunks_source", table_name="rag_chunks", schema="bim")
    op.drop_table("rag_chunks", schema="bim")
    op.drop_index("ix_bim_rag_sources_metadata_gin", table_name="rag_sources", schema="bim")
    op.drop_index("ix_bim_rag_sources_discipline", table_name="rag_sources", schema="bim")
    op.drop_index("ix_bim_rag_sources_type_active", table_name="rag_sources", schema="bim")
    op.drop_table("rag_sources", schema="bim")

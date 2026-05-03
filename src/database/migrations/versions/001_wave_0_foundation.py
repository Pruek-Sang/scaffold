"""
Wave 0 Foundation — SCAFFOLD Neon DB
=====================================
Revision ID: 001_wave_0_foundation
Revises: None (initial migration)

Creates:
  - Extensions: pgcrypto
  - Schemas: admin, bim, audit
  - Tables:
      admin.users
      admin.auth_sessions
      admin.roles
      admin.user_roles      (global-only — NO project_id)
      audit.audit_events
      audit.liability_events
  - Functions:
      set_updated_at()            — trigger function for updated_at columns
      audit.log_audit_event()     — insert into audit.audit_events
      audit.record_liability_event() — insert into audit.liability_events
  - Append-only guard triggers on audit.audit_events and audit.liability_events

Design decisions (ADR-001, ADR-002, ADR-003):
  - UUID v4 primary keys via gen_random_uuid()
  - TIMESTAMPTZ for all timestamps
  - admin.user_roles is global only — project-scoped roles deferred to bim.project_members (Wave 1)
  - Email verification deferred — no email_verified_at column in this migration
  - No seed data in Phase 1 (roles seeded in Phase 3 after research model)
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "001_wave_0_foundation"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================================================================
    # 1. Extensions
    # =========================================================================
    op.execute('CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public')

    # =========================================================================
    # 2. Schemas
    # =========================================================================
    op.execute('CREATE SCHEMA IF NOT EXISTS admin')
    op.execute('CREATE SCHEMA IF NOT EXISTS bim')
    op.execute('CREATE SCHEMA IF NOT EXISTS audit')

    # =========================================================================
    # 3. Tables — admin schema
    # =========================================================================

    # -- admin.users ----------------------------------------------------------
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('email', sa.VARCHAR(320), nullable=False),
        sa.Column('password_hash', sa.TEXT, nullable=False),
        sa.Column('display_name', sa.VARCHAR(255), nullable=False),
        sa.Column('is_active', sa.BOOLEAN, nullable=False,
                  server_default=sa.text('true')),
        sa.Column('is_superuser', sa.BOOLEAN, nullable=False,
                  server_default=sa.text('false')),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema='admin',
    )
    op.create_index('ix_admin_users_email', 'users', ['email'],
                    unique=True, schema='admin')

    # -- admin.auth_sessions --------------------------------------------------
    op.create_table(
        'auth_sessions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('admin.users.id', ondelete='CASCADE'),
                  nullable=False),
        sa.Column('refresh_token_hash', sa.TEXT, nullable=False),
        sa.Column('ip_address', sa.VARCHAR(45), nullable=True),
        sa.Column('user_agent', sa.TEXT, nullable=True),
        sa.Column('is_revoked', sa.BOOLEAN, nullable=False,
                  server_default=sa.text('false')),
        sa.Column('expires_at', sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema='admin',
    )
    op.create_index('ix_admin_auth_sessions_user_id', 'auth_sessions',
                    ['user_id'], schema='admin')

    # -- admin.roles ----------------------------------------------------------
    op.create_table(
        'roles',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('name', sa.VARCHAR(100), nullable=False),
        sa.Column('description', sa.TEXT, nullable=True),
        sa.Column('is_system', sa.BOOLEAN, nullable=False,
                  server_default=sa.text('false')),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema='admin',
    )
    op.create_index('ix_admin_roles_name', 'roles', ['name'],
                    unique=True, schema='admin')

    # -- admin.user_roles (global only — NO project_id) -----------------------
    # Per user decision "Option B": project-scoped roles deferred to
    # bim.project_members in Wave 1. This table is purely global.
    op.create_table(
        'user_roles',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('admin.users.id', ondelete='CASCADE'),
                  nullable=False),
        sa.Column('role_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('admin.roles.id', ondelete='CASCADE'),
                  nullable=False),
        sa.Column('granted_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column('granted_by', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('admin.users.id', ondelete='SET NULL'),
                  nullable=True),
        schema='admin',
    )
    op.create_index('ix_admin_user_roles_user_id', 'user_roles',
                    ['user_id'], schema='admin')
    op.create_index('ix_admin_user_roles_role_id', 'user_roles',
                    ['role_id'], schema='admin')
    op.create_unique_constraint(
        'uq_admin_user_roles_user_role',
        'user_roles',
        ['user_id', 'role_id'],
        schema='admin',
    )

    # =========================================================================
    # 4. Tables — audit schema
    # =========================================================================

    # -- audit.audit_events ---------------------------------------------------
    op.create_table(
        'audit_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('actor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('admin.users.id', ondelete='SET NULL'),
                  nullable=True),
        sa.Column('action', sa.VARCHAR(100), nullable=False),
        sa.Column('entity_type', sa.VARCHAR(100), nullable=True),
        sa.Column('entity_id', sa.VARCHAR(255), nullable=True),
        sa.Column('changes', postgresql.JSONB, nullable=True),
        sa.Column('metadata', postgresql.JSONB, nullable=True),
        sa.Column('ip_address', sa.VARCHAR(45), nullable=True),
        sa.Column('occurred_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema='audit',
    )
    op.create_index('ix_audit_audit_events_actor_id', 'audit_events',
                    ['actor_id'], schema='audit')
    op.create_index('ix_audit_audit_events_action', 'audit_events',
                    ['action'], schema='audit')
    op.create_index('ix_audit_audit_events_entity', 'audit_events',
                    ['entity_type', 'entity_id'], schema='audit')
    op.create_index('ix_audit_audit_events_occurred_at', 'audit_events',
                    ['occurred_at'], schema='audit')

    # -- audit.liability_events -----------------------------------------------
    op.create_table(
        'liability_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('actor_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('admin.users.id', ondelete='SET NULL'),
                  nullable=True),
        sa.Column('action', sa.VARCHAR(100), nullable=False),
        sa.Column('entity_type', sa.VARCHAR(100), nullable=True),
        sa.Column('entity_id', sa.VARCHAR(255), nullable=True),
        sa.Column('previous_state', postgresql.JSONB, nullable=True),
        sa.Column('new_state', postgresql.JSONB, nullable=True),
        sa.Column('signature_hash', sa.TEXT, nullable=True),
        sa.Column('legal_reference', sa.TEXT, nullable=True),
        sa.Column('metadata', postgresql.JSONB, nullable=True),
        sa.Column('occurred_at', sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema='audit',
    )
    op.create_index('ix_audit_liability_events_actor_id', 'liability_events',
                    ['actor_id'], schema='audit')
    op.create_index('ix_audit_liability_events_action', 'liability_events',
                    ['action'], schema='audit')
    op.create_index('ix_audit_liability_events_entity', 'liability_events',
                    ['entity_type', 'entity_id'], schema='audit')
    op.create_index('ix_audit_liability_events_occurred_at', 'liability_events',
                    ['occurred_at'], schema='audit')

    # =========================================================================
    # 5. Functions
    # =========================================================================

    # -- set_updated_at() -----------------------------------------------------
    # Trigger function that sets updated_at = NOW() on row modification.
    op.execute("""
        CREATE OR REPLACE FUNCTION set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        COMMENT ON FUNCTION set_updated_at() IS
        'Trigger function: sets updated_at column to current timestamp on row modification';
    """)

    # -- audit.log_audit_event() ---------------------------------------------
    # Inserts a row into audit.audit_events and returns the UUID.
    # See src/database/schemas/ or README for full signature documentation.
    op.execute("""
        CREATE OR REPLACE FUNCTION audit.log_audit_event(
            p_action         VARCHAR(100),
            p_actor_id       UUID DEFAULT NULL,
            p_entity_type    VARCHAR(100) DEFAULT NULL,
            p_entity_id      VARCHAR(255) DEFAULT NULL,
            p_changes        JSONB DEFAULT NULL,
            p_metadata       JSONB DEFAULT NULL,
            p_ip_address     VARCHAR(45) DEFAULT NULL
        )
        RETURNS UUID AS $$
        DECLARE
            v_id UUID;
        BEGIN
            INSERT INTO audit.audit_events
                (actor_id, action, entity_type, entity_id, changes, metadata, ip_address)
            VALUES
                (p_actor_id, p_action, p_entity_type, p_entity_id, p_changes, p_metadata, p_ip_address)
            RETURNING id INTO v_id;
            RETURN v_id;
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)
    op.execute("""
        COMMENT ON FUNCTION audit.log_audit_event IS
        'Inserts an audit event and returns the event UUID. SECURITY DEFINER so service layer can insert via this function regardless of RLS.';
    """)

    # -- audit.record_liability_event() --------------------------------------
    # Inserts a row into audit.liability_events and returns the UUID.
    # liability_events are append-only, legally-significant records.
    op.execute("""
        CREATE OR REPLACE FUNCTION audit.record_liability_event(
            p_action           VARCHAR(100),
            p_actor_id         UUID DEFAULT NULL,
            p_entity_type      VARCHAR(100) DEFAULT NULL,
            p_entity_id        VARCHAR(255) DEFAULT NULL,
            p_previous_state   JSONB DEFAULT NULL,
            p_new_state        JSONB DEFAULT NULL,
            p_signature_hash   TEXT DEFAULT NULL,
            p_legal_reference  TEXT DEFAULT NULL,
            p_metadata         JSONB DEFAULT NULL
        )
        RETURNS UUID AS $$
        DECLARE
            v_id UUID;
        BEGIN
            INSERT INTO audit.liability_events
                (actor_id, action, entity_type, entity_id, previous_state,
                 new_state, signature_hash, legal_reference, metadata)
            VALUES
                (p_actor_id, p_action, p_entity_type, p_entity_id, p_previous_state,
                 p_new_state, p_signature_hash, p_legal_reference, p_metadata)
            RETURNING id INTO v_id;
            RETURN v_id;
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)
    op.execute("""
        COMMENT ON FUNCTION audit.record_liability_event IS
        'Inserts a liability event and returns the event UUID. SECURITY DEFINER for service-layer access.';
    """)

    # =========================================================================
    # 6. Append-only guard triggers (audit tables)
    # =========================================================================
    # These triggers prevent UPDATE/DELETE on audit tables at the database
    # level as a defence-in-depth measure. Even if application-layer code
    # errs, the DB will reject mutations to audit records.
    # =========================================================================

    # Rejection function (covers UPDATE, DELETE, and TRUNCATE)
    op.execute("""
        CREATE OR REPLACE FUNCTION audit.reject_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'Append-only table: % is not permitted on %.%',
                TG_OP, TG_TABLE_SCHEMA, TG_TABLE_NAME
                USING HINT = 'audit tables are append-only by design. Insert new rows to correct errors.';
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql;
    """)

    # Attach guards (UPDATE, DELETE, TRUNCATE — note: TRUNCATE requires BEFORE TRUNCATE
    # statement-level trigger, not FOR EACH ROW)
    op.execute("""
        CREATE TRIGGER trg_audit_events_append_only
            BEFORE UPDATE OR DELETE ON audit.audit_events
            FOR EACH ROW EXECUTE FUNCTION audit.reject_mutation();
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_events_no_truncate
            BEFORE TRUNCATE ON audit.audit_events
            FOR EACH STATEMENT EXECUTE FUNCTION audit.reject_mutation();
    """)
    op.execute("""
        CREATE TRIGGER trg_liability_events_append_only
            BEFORE UPDATE OR DELETE ON audit.liability_events
            FOR EACH ROW EXECUTE FUNCTION audit.reject_mutation();
    """)
    op.execute("""
        CREATE TRIGGER trg_liability_events_no_truncate
            BEFORE TRUNCATE ON audit.liability_events
            FOR EACH STATEMENT EXECUTE FUNCTION audit.reject_mutation();
    """)

    # Attach updated_at triggers to tables that have an updated_at column
    op.execute("""
        CREATE TRIGGER trg_users_set_updated_at
            BEFORE UPDATE ON admin.users
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_auth_sessions_set_updated_at
            BEFORE UPDATE ON admin.auth_sessions
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_roles_set_updated_at
            BEFORE UPDATE ON admin.roles
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)


def downgrade() -> None:
    # =========================================================================
    # 1. Drop triggers (order: depends on tables)
    # =========================================================================
    op.execute("DROP TRIGGER IF EXISTS trg_roles_set_updated_at ON admin.roles")
    op.execute("DROP TRIGGER IF EXISTS trg_auth_sessions_set_updated_at ON admin.auth_sessions")
    op.execute("DROP TRIGGER IF EXISTS trg_users_set_updated_at ON admin.users")
    op.execute("DROP TRIGGER IF EXISTS trg_liability_events_no_truncate ON audit.liability_events")
    op.execute("DROP TRIGGER IF EXISTS trg_liability_events_append_only ON audit.liability_events")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_no_truncate ON audit.audit_events")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_events_append_only ON audit.audit_events")

    # =========================================================================
    # 2. Drop functions (order: no dependencies after triggers gone)
    # =========================================================================
    op.execute("DROP FUNCTION IF EXISTS audit.reject_mutation() CASCADE")
    # NOTE: parameter order must match the current function signatures (p_action first, then p_actor_id, etc.)
    # PostgreSQL DROP FUNCTION uses the full signature to uniquely identify overloaded functions.
    op.execute("DROP FUNCTION IF EXISTS audit.record_liability_event(VARCHAR(100), UUID, VARCHAR(100), VARCHAR(255), JSONB, JSONB, TEXT, TEXT, JSONB) CASCADE")
    op.execute("DROP FUNCTION IF EXISTS audit.log_audit_event(VARCHAR(100), UUID, VARCHAR(100), VARCHAR(255), JSONB, JSONB, VARCHAR(45)) CASCADE")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at() CASCADE")

    # =========================================================================
    # 3. Drop tables (audit first — they reference admin.users via FK)
    # =========================================================================
    op.drop_table('liability_events', schema='audit')
    op.drop_table('audit_events', schema='audit')
    op.drop_table('user_roles', schema='admin')
    op.drop_table('roles', schema='admin')
    op.drop_table('auth_sessions', schema='admin')
    op.drop_table('users', schema='admin')

    # =========================================================================
    # 4. Drop schemas (CASCADE drops all remaining objects)
    # =========================================================================
    op.execute('DROP SCHEMA IF EXISTS bim CASCADE')
    op.execute('DROP SCHEMA IF EXISTS audit CASCADE')
    op.execute('DROP SCHEMA IF EXISTS admin CASCADE')

    # =========================================================================
    # 5. Drop extension
    # =========================================================================
    op.execute('DROP EXTENSION IF EXISTS pgcrypto')

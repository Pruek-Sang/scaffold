"""Live Neon verification for Phase 1 Wave 0 migration.

Queries:
  - Schemas (admin, audit, bim)
  - Tables in admin + audit
  - Functions (set_updated_at, audit.*)
  - Triggers via pg_trigger/pg_class/pg_namespace (includes TRUNCATE triggers)
  - Append-only behaviour: tries INSERT, then rejects UPDATE, DELETE, TRUNCATE

Reads DATABASE_URL from the environment only. Never prints secrets.
"""

from __future__ import annotations

import os
from typing import Any

import psycopg2


def _database_url() -> str:
    value = os.environ.get("DATABASE_URL", "").strip()
    if not value:
        raise RuntimeError("DATABASE_URL is required")
    return value.replace("postgresql+asyncpg://", "postgresql://", 1)


def _query_triggers_via_pg_catalog(cur: Any) -> list[str]:
    """Return triggers as ['schema.table:trigger_name'] using pg_trigger.

    information_schema.triggers omits statement-level triggers (e.g. TRUNCATE).
    pg_trigger includes all trigger types.
    """
    cur.execute(
        """
        SELECT concat(ns.nspname, '.', cls.relname, ':', tg.tgname)
        FROM pg_trigger tg
        JOIN pg_class cls ON cls.oid = tg.tgrelid
        JOIN pg_namespace ns ON ns.oid = cls.relnamespace
        WHERE ns.nspname IN ('admin', 'audit')
          AND NOT tg.tgisinternal
        ORDER BY 1
        """
    )
    return [row[0] for row in cur.fetchall()]


def _verify_append_only_behaviour(cur: Any, conn: Any) -> None:
    """Verify audit.audit_events is truly append-only.

    Inserts one probe event via audit.log_audit_event(), then verifies that
    UPDATE, DELETE, and TRUNCATE are each rejected with an exception and
    rollback after each attempt.

    The probe event may remain in the table after the test. It is tagged
    with action='verification.append_only_probe' and metadata
    source='scratch/neon_verify_wave0.py'.
    """

    # --- 1. INSERT via the dedicated function --------------------------------
    cur.execute(
        """
        SELECT audit.log_audit_event(
            p_action    := 'verification.append_only_probe',
            p_actor_id  := NULL,
            p_entity_type := 'verification',
            p_metadata  := '{"source": "scratch/neon_verify_wave0.py"}'::jsonb
        )
        """
    )
    probe_row = cur.fetchone()
    assert probe_row is not None, "audit.log_audit_event() returned NULL"
    probe_id = probe_row[0]
    assert isinstance(probe_id, str) or hasattr(probe_id, "hex"), (
        f"probe_id is not a UUID: {type(probe_id).__name__} = {probe_id!r}"
    )
    conn.commit()

    # Verify it was actually written
    cur.execute(
        "SELECT id FROM audit.audit_events WHERE id = %s::uuid",
        (probe_id,),
    )
    assert cur.fetchone() is not None, (
        f"Probe event {probe_id} not found after insert"
    )

    # Read the event back for verification
    cur.execute(
        "SELECT action, metadata FROM audit.audit_events WHERE id = %s::uuid",
        (probe_id,),
    )
    probe_row = cur.fetchone()
    assert probe_row is not None
    assert probe_row[0] == "verification.append_only_probe"
    assert probe_row[1] == {"source": "scratch/neon_verify_wave0.py"}

    # --- 2. UPDATE must be rejected ------------------------------------------
    cur.execute("BEGIN")
    try:
        cur.execute(
            "UPDATE audit.audit_events SET action = 'tampered' WHERE id = %s::uuid",
            (probe_id,),
        )
        raise AssertionError("UPDATE on audit.audit_events was NOT rejected")
    except AssertionError:
        # Re-raise if the mutation silently succeeded — do NOT swallow.
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        # Expected — append-only guard rejected the mutation via a database error.

    # --- 3. DELETE must be rejected ------------------------------------------
    cur.execute("BEGIN")
    try:
        cur.execute(
            "DELETE FROM audit.audit_events WHERE id = %s::uuid",
            (probe_id,),
        )
        raise AssertionError("DELETE on audit.audit_events was NOT rejected")
    except AssertionError:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        # Expected.

    # --- 4. TRUNCATE must be rejected ----------------------------------------
    cur.execute("BEGIN")
    try:
        cur.execute("TRUNCATE audit.audit_events")
        raise AssertionError("TRUNCATE on audit.audit_events was NOT rejected")
    except AssertionError:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        # Expected.

    # Probe event remains in the table (append-only). No further cleanup attempted.


def main() -> None:
    conn = psycopg2.connect(_database_url())
    conn.autocommit = False
    try:
        cur = conn.cursor()

        # --- Schemas ---------------------------------------------------------
        cur.execute(
            """
            SELECT schema_name
            FROM information_schema.schemata
            WHERE schema_name IN ('admin', 'bim', 'audit')
            ORDER BY schema_name
            """
        )
        schemas = [row[0] for row in cur.fetchall()]

        # --- Tables ----------------------------------------------------------
        cur.execute(
            """
            SELECT concat(table_schema, '.', table_name)
            FROM information_schema.tables
            WHERE table_schema IN ('admin', 'audit', 'bim')
              AND table_type = 'BASE TABLE'
            ORDER BY 1
            """
        )
        tables = [row[0] for row in cur.fetchall()]

        # --- Functions -------------------------------------------------------
        cur.execute(
            """
            SELECT concat(n.nspname, '.', p.proname)
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE (n.nspname = 'audit' AND p.proname IN (
                    'log_audit_event',
                    'record_liability_event',
                    'reject_mutation'
                  ))
               OR (n.nspname = 'public' AND p.proname = 'set_updated_at')
            ORDER BY 1
            """
        )
        functions = [row[0] for row in cur.fetchall()]

        # --- Triggers (pg_catalog — includes TRUNCATE) -----------------------
        triggers = _query_triggers_via_pg_catalog(cur)

        # =====================================================================
        # Assertions
        # =====================================================================

        expected_schemas = ["admin", "audit", "bim"]
        if schemas != expected_schemas:
            raise AssertionError(f"schemas mismatch: {schemas!r}")

        expected_tables = {
            "admin.auth_sessions",
            "admin.roles",
            "admin.user_roles",
            "admin.users",
            "audit.audit_events",
            "audit.liability_events",
        }
        if not expected_tables.issubset(set(tables)):
            raise AssertionError(
                f"missing tables: {sorted(expected_tables - set(tables))!r}"
            )

        forbidden_tokens = [
            "projects",
            "rooms",
            "conversations",
            "messages",
            "price",
            "catalog",
            "products",
        ]
        forbidden_tables = [
            table for table in tables if any(token in table for token in forbidden_tokens)
        ]
        if forbidden_tables:
            raise AssertionError(
                f"forbidden Wave 0 tables found: {forbidden_tables!r}"
            )

        expected_functions = {
            "audit.log_audit_event",
            "audit.record_liability_event",
            "audit.reject_mutation",
            "public.set_updated_at",
        }
        if not expected_functions.issubset(set(functions)):
            raise AssertionError(
                f"missing functions: {sorted(expected_functions - set(functions))!r}"
            )

        expected_triggers = {
            "audit.audit_events:trg_audit_events_append_only",
            "audit.audit_events:trg_audit_events_no_truncate",
            "audit.liability_events:trg_liability_events_append_only",
            "audit.liability_events:trg_liability_events_no_truncate",
            "admin.auth_sessions:trg_auth_sessions_set_updated_at",
            "admin.roles:trg_roles_set_updated_at",
            "admin.users:trg_users_set_updated_at",
        }
        if not expected_triggers.issubset(set(triggers)):
            raise AssertionError(
                f"missing triggers: {sorted(expected_triggers - set(triggers))!r}"
            )

        # --- Append-only behaviour verification ------------------------------
        _verify_append_only_behaviour(cur, conn)

        print(
            "Neon schema verification PASS; "
            f"schemas={','.join(schemas)}; "
            f"tables={','.join(tables)}; "
            f"trigger_count={len(triggers)}; "
            "append-only guards OK"
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()

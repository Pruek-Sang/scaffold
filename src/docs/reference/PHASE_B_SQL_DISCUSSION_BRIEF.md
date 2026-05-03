---
title: "SCAFFOLD — Phase B SQL Discussion Brief"
created: "2026-05-02"
updated: "2026-05-02"
status: canonical
type: reference
tags: [phase-b, sql, discussion, boundary, bootstrap]
importance: core
---

# Phase B SQL Discussion Brief

> **Read this before writing any SQL or migration code.**
> This document marks the boundary between Phase A (documentation patch) and Phase B (Wave 0 DB Bootstrap).
> All SQL-related decisions are deferred to the discussion — this brief captures the unresolved choices.

---

## Status

**No SQL has been written.** Phase A documentation patch is complete. Wave 0 schema is designed (this document + `BIM_DB_RECONCILED.md` + supporting ADRs). The next step is a focused SQL discussion with the user to finalize implementation details.

## Wave 0 Objective

Create foundational PostgreSQL schemas, admin/auth tables, audit/legal tables, and utility functions within a Neon PostgreSQL database using Alembic for migration management.

**Three schemas:** `bim`, `admin`, `audit`
**Six tables:** `admin.users`, `admin.auth_sessions`, `admin.roles`, `admin.user_roles`, `audit.audit_events`, `audit.liability_events`
**Three functions:** `set_updated_at()` (trigger), `log_audit_event()`, `record_liability_event()`

## Schema Design Summary

### `admin` Schema

| Table | Purpose | Key Columns (Conceptual) |
|-------|---------|--------------------------|
| `users` | Core user identity | id, email, hashed_password, display_name, is_active, created_at, updated_at |
| `auth_sessions` | Refresh token management | id, user_id, refresh_token_hash, expires_at, revoked_at, created_at |
| `roles` | Role definitions | id, name, description, created_at |
| `user_roles` | User-to-role mapping | id, user_id, role_id, granted_by, created_at |

### `audit` Schema

| Table | Purpose | Key Columns (Conceptual) |
|-------|---------|--------------------------|
| `audit_events` | Append-only data mutation log | id, project_id, actor_user_id, event_type, entity_type, entity_id, before_json, after_json, metadata, ip_address, user_agent, created_at |
| `liability_events` | Append-only legal touchpoints | id, project_id, design_run_id, user_id, event_type, disclaimer_version, content_snapshot, accepted_at, ip_address, user_agent, created_at |

### Planned Functions

| Function | Location | Signature (Conceptual) |
|----------|----------|------------------------|
| `set_updated_at()` | `bim` schema | `RETURNS TRIGGER` — sets `NEW.updated_at = NOW()` |
| `log_audit_event()` | `audit` schema | `(project_id, actor_user_id, event_type, entity_type, entity_id, before_json, after_json, metadata, ip_address, user_agent) RETURNS UUID` |
| `record_liability_event()` | `audit` schema | `(project_id, design_run_id, user_id, event_type, disclaimer_version, content_snapshot, accepted_at, ip_address, user_agent) RETURNS UUID` |

## Unresolved SQL Choices

The following details are **intentionally left open** for the SQL discussion:

| # | Issue | Options | Affects |
|---|-------|---------|---------|
| 1 | `source_table` allow-list mechanism | CHECK constraint vs. dedicated `source_tables` reference table | `calc_results`, `boq_items`, `drawing_objects` |
| 2 | `kind` enum for catalog entries | PostgreSQL ENUM vs. TEXT with app validation | `catalog_entries` |
| 3 | Column types for specific fields | UUID primary keys (with gen_random_uuid()), TIMESTAMPTZ vs. TIMESTAMP, TEXT vs. VARCHAR(n) | All tables |
| 4 | FK policies | ON DELETE CASCADE vs. RESTRICT vs. SET NULL per relationship | All FK relationships |
| 5 | Index strategy | Indexes beyond PK and FK — GIN on JSONB? Unique constraints? Composite indexes? | All tables |
| 6 | Alembic migration ordering | Single initial migration vs. schema-per-migration (bootstrap schemas first, then admin, then audit) | Migration structure |
| 7 | Function body | Exact PL/pgSQL implementation of `set_updated_at()`, `log_audit_event()`, `record_liability_event()` | Three functions |
| 8 | `audit_events` trigger vs. service-layer | Auto-trigger via PG trigger vs. explicit service-layer call | Audit coverage |
| 9 | Row-level security (RLS) | Whether to enable RLS on Wave 0 tables immediately | admin.users, auth_sessions |
| 10 | Extension setup | `pgcrypto`, `uuid-ossp`, `pg_trgm` — which to enable in initial migration | Migration |

## Questions for User

1. **Neon project access:** Confirm Neon project exists and connection string is available. Alembic needs a target database URL.
2. **Migration root:** Should Alembic migrations live in `src/database/migrations/` under this repo, or in a separate infra repo?
3. **Alembic naming convention:** Preferred naming convention for migration revisions (e.g., `wave_0_bootstrap`, `descriptive_snake_case`)?
4. **Trigger preference:** Auto-audit via Postgres triggers, or explicit application-layer audit calls? (The ADR recommends service-layer calls, but trigger approach has merits for completeness.)
5. **Schema creation:** Should `CREATE SCHEMA` be in the same migration as tables, or as a separate preparatory step?

## What Happens Next

1. User reviews this brief and the updated docs.
2. User and agent hold the SQL discussion (unresolved choices above).
3. Once choices are finalized, Phase B execution begins:
   - Alembic initialization (`alembic init` with multi-schema config)
   - Wave 0 migration (schemas, admin tables, audit tables, functions)
   - Verification migration runs cleanly
4. Phase C (Wave 1: Spec Compiler Core / LOD 100-200) follows.

---

## Related

- [BIM_DB_RECONCILED.md](BIM_DB_RECONCILED.md) — Wave 0 section
- [ADR-004: Polymorphic Result Trace](../adr/ADR-004-polymorphic-result-trace.md) — `source_table` allow-list strategy
- [ADR-008: Append-Only Audit/Liability](../adr/ADR-008-append-only-audit-liability.md) — Audit table design
- [ADR-009: Schema Namespaces](../adr/ADR-009-schema-namespaces.md) — Schema organization
- [ADR-011: Room as Primary BIM Unit](../adr/ADR-011-room-as-primary-bim-unit.md)
- [ADR-012: Catalog Polymorphism JSONB](../adr/ADR-012-catalog-polymorphism-jsonb.md)
- [EXECUTION_SEQUENCE_CONVERGED.md](../EXECUTION_SEQUENCE_CONVERGED.md) — Phase B definition

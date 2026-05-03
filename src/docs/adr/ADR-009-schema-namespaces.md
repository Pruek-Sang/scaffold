---
title: "ADR-009: Schema Namespaces — bim, admin, audit"
status: accepted
date: 2026-05-02
tags: [adr, schema, namespace, organization]
---

# ADR-009: Schema Namespaces — `bim`, `admin`, `audit`

## Status

Accepted

## Context

The ACA Mozart Supabase audit revealed a significant anti-pattern: multiple unrelated domains (dating app, BIM catalog, admin portal, AI memory) were mixed in one public schema with overlapping table names and inconsistent RLS. SCAFFOLD must avoid this from the start.

A single `public` schema for all tables is the simplest choice but creates ambiguity as the system grows (auth tables, BIM data, catalog, admin, audit, RAG documents all in one namespace). It also makes permission management harder at the schema level.

## Decision

Use three PostgreSQL schemas within the same database:

| Schema | Contents | Access Pattern |
|--------|----------|----------------|
| `bim` | Project data: floors, rooms, runtime tables, project_specs, design_runs, results, BOQ, drawing, exports | Application CRUD — all users |
| `admin` | Auth sessions, roles, user_roles, admin_audit_logs, security_events, user_consents | Auth/admin services only |
| `audit` | `audit_events`, `liability_events` | Append-only — service layer only |

## Consequences

### Positive

- Clear ownership: BIM domain code only touches `bim.*`, auth code only touches `admin.*`.
- Schema-level permission grants are possible (e.g., read-only for reporting on `audit.*`, write for workers on `bim.*`).
- Avoids naming conflicts as the system grows.
- Migration scoping is clearer — Alembic can group by schema.

### Negative

- Slightly more complex migration bootstrap (must create schemas before tables).
- Cross-schema queries use three-part names (`bim.rooms`, `admin.users`) — slightly verbose but explicit.
- Application code must specify schema in ORM model `__tablename__` or `metadata.schema`.

### Neutral

- `catalog_entries` and `price_books` reside in `bim` schema (they are reference data, not admin data).
- `document_chunks` (RAG) lives in `bim` schema — it is project-accessible content.
- The `projects` table is in `bim` schema — the root entity of the BIM domain.

## Implementation Notes

```sql
CREATE SCHEMA IF NOT EXISTS bim;
CREATE SCHEMA IF NOT EXISTS admin;
CREATE SCHEMA IF NOT EXISTS audit;
```

- SQLAlchemy: `__table_args__ = {"schema": "bim"}` per model, or set `metadata = MetaData(schema="bim")` for the BIM model set.
- Alembic: `version_table_schema` in `env.py` to control per-schema migration.
- Application DB user needs schema-level privileges: `GRANT USAGE ON SCHEMA bim TO app_user; GRANT ALL ON ALL TABLES IN SCHEMA bim TO app_user;` (same for admin/audit as needed).

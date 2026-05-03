# Database Application Usage Map

Status: baseline audit + live Supabase read-only MCP audit completed  
Date: 2026-05-01  
Scope: SCAFFOLD backend/database usage, Supabase/DB audit strategy, Second Brain foundation

## 1. Executive Summary

SCAFFOLD currently has database infrastructure wiring, but not yet concrete domain schema implementation in the repository. Live Supabase MCP audit shows two existing Supabase projects with substantial schema/data that can inform SCAFFOLD's domain design.

- Primary application DB direction: PostgreSQL via FastAPI + SQLAlchemy async engine.
- Runtime target already proven previously: Neon PostgreSQL connectivity.
- Auxiliary DB discovery path: Supabase MCP read-only connectors configured in OpenCode.
- Current repo has DB connection/session lifecycle code, but no ORM models, repositories, services, migrations, DDL schema files, or seed files.
- Live Supabase metadata can explain existing product/domain patterns, seed/master data, and security gaps.
- Therefore SCAFFOLD's source of truth should be: repo architecture for implementation style + live Supabase audit for legacy/domain context + future Alembic migrations for reproducibility.

## 1.1 Live Supabase MCP Audit Summary

Audit path:

- OpenCode MCP configured with `read_only=true` for both projects.
- OAuth completed via `npx --yes opencode-ai@latest mcp auth ...`.
- `opencode run` required clearing inherited `OPENCODE*` environment variables; otherwise the nested CLI attempted to reuse the host session and failed with `Session not found`.
- No schema/data mutations were performed.

### Projects audited

| MCP name | Project role inferred from schema | Status |
|---|---|---|
| `supabase_sigma_alpha` | Industrial quality / manufacturing intelligence | connected, read-only audited |
| `supabase_aca_mozart` | Multi-domain SaaS: dating app + BIM catalog/session engine + admin portal | connected, read-only audited |

## 2. Current DB/Application Architecture

### Backend framework

- FastAPI application.
- DB lifecycle managed during app lifespan startup/shutdown.
- Health/API routers are separated from application bootstrap.

### DB access style

- SQLAlchemy async stack.
- Driver: `asyncpg`.
- Session factory: `async_sessionmaker`.
- Dependency injection pattern: `AsyncSession` yielded through FastAPI dependency.
- Migration responsibility is intended to belong to Alembic, not app startup.

### Transaction boundary expectation

The current code establishes sessions but does not yet expose concrete repository/service code. Expected future style should be:

1. API route receives request.
2. Route injects `AsyncSession`.
3. Service performs business operation.
4. Repository performs database reads/writes.
5. Commit/rollback boundaries are explicit and testable.

## 3. Confirmed DB-Related Files

| File | Role | Current State |
|---|---|---|
| `src/backend/app/core/database.py` | Async SQLAlchemy engine/session/dependency setup | Implemented |
| `src/backend/app/core/config.py` | Pydantic settings, DB env config | Implemented |
| `src/backend/main.py` | App lifecycle calls DB init/close | Implemented |
| `docker-compose.yml` | Local PostgreSQL service and schema mount | Implemented |
| `.env.example` | Non-secret DB configuration template | Implemented |
| `src/database/README.md` | Intended database architecture/migration/seed policy | Implemented as documentation |
| `src/docs/DB connector MCP.txt` | Supabase MCP read-only connector instructions | Implemented as documentation |

## 4. Confirmed Missing Implementation Pieces

Verified by targeted reader audit:

| Area | Status |
|---|---|
| `src/backend/app/models/` | only `__init__.py`; no concrete ORM models |
| `src/backend/app/repositories/` | only `__init__.py`; no repository implementations |
| `src/backend/app/services/` | only `__init__.py`; no service implementations |
| `src/database/migrations/` | no migration files found |
| `src/database/seeds/` | no seed files found |
| `src/database/schemas/` | no initial DDL schema files found |
| Alembic config | no `alembic.ini` or migration `env.py` found |
| seed/migration glob search | no `*seed*.*` or `*migration*.*` implementation files found |

## 5. Seed Data Inventory

Repo-side seed inventory is currently empty.

What exists:

- `src/database/README.md` describes the intended seed policy.
- Docker Compose expects schema bootstrap files from `src/database/schemas`.

What does not exist yet:

- No seed scripts.
- No fixture data.
- No reference/master-data inserts.
- No migration-controlled schema history.

Conclusion: seed data cannot be inferred from code. It must come from live DB metadata, Supabase export, or future seed files.

## 6. Supabase Read-Only Audit Targets

OpenCode config contains two read-only Supabase MCP entries:

| MCP name | Mode | Purpose |
|---|---|---|
| `supabase_sigma_alpha` | read-only | Supabase project metadata/data discovery |
| `supabase_aca_mozart` | read-only | Supabase project metadata/data discovery |

These are auxiliary discovery sources. They must not replace the Neon primary DB decision unless explicitly redesigned.

## 6.1 Supabase Live Schema Topology

### `supabase_sigma_alpha`

Domain: industrial quality / manufacturing intelligence.

Key extensions:

- `pgcrypto`
- `pg_stat_statements`
- `uuid-ossp`
- `vector`
- `supabase_vault`

Public schema contains 28 tables and no public/auth views were observed.

Active/high-signal tables:

| Table | Rows | Role |
|---|---:|---|
| `spc_measurements` | 67,525 | Statistical Process Control readings |
| `audit_logs` | 3,454 | audit trail |
| `coq_records` | 2,580 | cost of quality records |
| `production_runs` | 2,150 | production run logs |
| `financial_data` | 1,844 | financial metrics |
| `maintenance_logs` | 1,716 | equipment maintenance logs |
| `equipment` | 594 | equipment master |
| `ingestion_log` | 249 | ingestion audit |
| `organizations` | 77 | organization master |
| `users` | 40 | app users linked to auth users |
| `defect_records` | 34 | defect tracking |
| `conversations` | 4 | LLM/chat sessions |
| `dmaic_projects` | 3 | DMAIC governance |
| `documents` | 3 | uploaded documents |
| `document_chunks` | 1 | chunked document text |

Empty but schema-defined tables:

- `files`
- `knowledge_bases`
- `connectors`
- `processing_tasks`
- `reports`
- `report_cells`
- `approval_workflows`
- `calculation_results`
- `comparisons`
- `compliance_checks`
- `data_lineage`
- `news_articles`

Design pattern:

- Strong operational manufacturing domain.
- Heavy factual/measurement tables.
- Organization/user tenancy exists.
- Many enum-like values are implemented with CHECK constraints.
- Foreign keys are extensive; indexing coverage should be reviewed.

Security posture:

- No ERROR-level findings were reported in the audit output.
- WARN-level issues include mutable `search_path` functions, SECURITY DEFINER execute grants, vector extension in public, and leaked password protection disabled.

### `supabase_aca_mozart`

Domain: multi-tenant SaaS combining dating/social features, BIM catalog/project-session engine, AI memory, and admin portal.

Key extensions:

- `pgcrypto`
- `pg_stat_statements`
- `uuid-ossp`
- `vector`
- `postgis`
- `supabase_vault`

Important schemas:

| Schema | Role |
|---|---|
| `public` | dating/social app, BIM public component tables, AI onboarding, transaction tables |
| `mozart` | project/session management with JSONB-heavy state |
| `amadeus` | BIM component catalog and derived views |
| `mind` | AI memory system |
| `admin_portal` | admin accounts, roles, permissions, activity logs |

Important public tables:

| Table | Rows | Role |
|---|---:|---|
| `spatial_ref_sys` | 8,500 | PostGIS SRID reference data |
| `virtual_gifts` | 5 | seed/master gift catalog |
| `ai_question_templates` | 5 | seed/master onboarding question templates |
| `world_chat_rooms` | 4 | geo chat room seeds/data |
| `user_profiles` | 2 | auth-linked profiles |
| `memories` | 2 | AI-generated memories with embeddings |
| most dating/BIM public tables | 0 | schema exists, no data yet |

Custom schema data:

| Schema.Table | Rows | Role |
|---|---:|---|
| `mozart.sessions` | 1,932 | session-based project state; JSONB-heavy |
| `mozart.projects` | 0 | project records tied to sessions |
| `amadeus.catalog` | 117 | BIM component/rule catalog master data |
| `mind.memories_text` | 8 | AI memory text |
| `mind.quotes` | 4 | quote/reference memory data |
| `admin_portal.spec_admins` | 4 | admin accounts |
| `admin_portal.spec_admin_roles` | 4 | role master data |
| `admin_portal.spec_admin_permissions` | 24 | permission grants |
| `admin_portal.spec_admin_activity_logs` | 0 | admin audit log |

Important views:

- Public: `master_view_cables`, `master_view_rules`, `memories_text`, plus PostGIS views.
- Amadeus: `v_cables`, `v_components`, `v_placement_rules`, `v_rules`, `v_derating`, `v_panelboards`, `v_circuit_templates`, `v_cable_specs`, `v_geometry_filters`, `v_project_config`, `v_qa_plans`, `v_route_plans`, `v_routing_rules`, `v_validation_rules`, `v_zone_bundles`.

BIM signal:

- `amadeus.catalog` is the strongest existing BIM master-data source.
- Catalog rows include component and placement-rule concepts.
- `mozart.sessions` stores evolving project/session state in JSONB fields such as rooms, loads, messages, partial requirements, current spec, MCP response, and undo history.
- Public BIM component tables exist but are mostly empty: `entities`, `component_rule_logic`, `component_derating_logic`, `component_vector_embedding`, `component_properties`, `component_costing`.

Security posture:

- 14 ERROR-level security findings were reported.
- Major issues: RLS disabled on many public tables, SECURITY DEFINER views, sensitive column exposure, and RLS-enabled tables with no policies.
- This project should not be copied into SCAFFOLD without security redesign.

## 7. Live DB Profile Coverage

The read-only MCP audit covered metadata and limited row-count/sample inspection.

### Metadata

- schemas
- tables
- columns, data types, nullable flags, defaults
- primary keys
- foreign keys
- unique constraints
- indexes
- views
- functions
- triggers
- RLS enabled/disabled status
- policies
- row counts per table

### Seed/data shape

- row count per table
- up to 3 sample rows for likely master/seed tables
- no binary/blob fields
- truncate long text
- mask sensitive fields

Sensitive-like fields to mask:

- email
- phone
- token
- password
- secret
- key
- address
- name-like personal fields

## 8. Table Usage Matrix

No concrete table usage matrix can be completed from repository code yet because models/repositories/services are absent.

Current matrix for repo-to-live mapping:

| Table/Cluster | DB Source | Code Usage in SCAFFOLD repo | Seed/Data State | Notes |
|---|---|---|---|---|
| FastAPI DB connection | repo | implemented | N/A | SQLAlchemy async/session lifecycle only |
| `src/backend/app/models/*` | repo | absent | N/A | no ORM model mapping yet |
| `src/backend/app/repositories/*` | repo | absent | N/A | no query/repository mapping yet |
| `src/database/migrations/*` | repo | absent | N/A | Alembic not initialized |
| Sigma manufacturing tables | Supabase Sigma | not referenced | substantial production/quality data | candidate reference domain, not SCAFFOLD source of truth |
| ACA `amadeus.catalog` | Supabase ACA | not referenced | 117 master catalog rows | strongest BIM catalog seed source |
| ACA `mozart.sessions` | Supabase ACA | not referenced | 1,932 sessions | useful for understanding project/session workflow style |
| ACA public dating tables | Supabase ACA | not referenced | mostly empty | probably unrelated to SCAFFOLD BIM core |
| ACA admin portal | Supabase ACA | not referenced | roles/permissions seeded | useful pattern but security must be reviewed |

## 9. Architecture Style Notes

Current style signals are positive but still skeletal:

- Clear separation intent: routes → services → repositories.
- Async PostgreSQL-first backend setup.
- Settings centralized through Pydantic.
- App startup validates DB connectivity with `SELECT 1`.
- Migrations intentionally delegated to Alembic.

Risk: documentation describes a mature data architecture, but implementation has not caught up yet. This mismatch can confuse future agents unless documented explicitly.

Live DB style signals:

- Sigma favors relational manufacturing analytics with CHECK constraints, audit trails, and high-volume measurement tables.
- ACA favors multi-domain schema separation and JSONB-heavy session/project state.
- ACA BIM catalog uses an `amadeus.catalog` master table plus many typed views as query surfaces.
- Future SCAFFOLD should avoid mixing dating/social/admin/BIM concerns in one public schema.
- Future SCAFFOLD should promote BIM catalog entities into explicit versioned schema/migration files rather than relying only on live DB state.

## 10. Risk Register

| Risk | Impact | Mitigation |
|---|---|---|
| Live DB schema differs from repo docs | Agents may build against wrong assumptions | Run read-only DB profile before schema design |
| No migrations yet | No reproducible schema history | Add Alembic before domain tables grow |
| No seed files yet | Seed data cannot be reconstructed from repo | Export seed inventory or implement seed scripts |
| Supabase vs Neon ambiguity | Wrong DB may become source of truth | Keep Neon as primary unless architecture changes |
| Empty code-side models/services | Cannot infer business rules from code | Use live DB + requirements discussion before implementation |
| ACA RLS/security errors | Copying schema blindly would reproduce unsafe access patterns | Redesign RLS/policies before any migration |
| ACA multi-domain coupling | Dating/social/BIM/admin concerns are mixed in one project | Extract only BIM-relevant concepts into SCAFFOLD |
| JSONB-heavy sessions | Flexible but hard to validate/index | Define typed JSON schemas or normalized companion tables |

## 11. Recommended Next Step

Recommended foundation path:

1. Treat Neon/PostgreSQL as SCAFFOLD's primary implementation DB.
2. Treat Supabase Sigma/ACA as reference/legacy knowledge sources only.
3. Extract BIM-relevant ACA concepts first:
   - `amadeus.catalog`
   - Amadeus views
   - `mozart.sessions` JSONB workflow shape
   - public component tables
4. Create SCAFFOLD-owned schema through Alembic migrations under `src/database/migrations/`.
5. Create explicit seed files under `src/database/seeds/` for BIM catalog/reference data.
6. Implement backend ORM models/repositories/services only after schema decisions are documented.

Do not clone the full ACA schema into SCAFFOLD. That would import unrelated dating/social tables and known security defects.

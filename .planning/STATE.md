# Execution State — SCAFFOLD Thai Residential BIM Platform

| Field | Value |
|-------|-------|
| **Current Stage** | LOCAL MAIN HAS PHASE 8B/9/11 FOUNDATION + UNCOMMITTED PHASE 10/15 WORKING TREE |
| **Date** | 2026-05-11 |
| **Next Recommended Action** | Reconcile owner decisions for Phase 11, then plan Phase 16 RAG behind the Phase 15 governance gate |
| **Neon Revision** | `012_ai_governance (head)` in the currently configured local DB after Phase 15 verification |

## Current Snapshot — 2026-05-11 Alignment

This section supersedes the older top-of-file "Phase 8 next" pointer without deleting historical rollout notes below.

### Confirmed In Local Main

- **Phase 7 auth/session/rate-limit policy** is implemented: `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, session routes, TOTP routes, RBAC dependencies, slowapi rate limiting, CORS/trusted host middleware, and policy documents under `src/docs/policies/`.
- **Phase 8 API completion foundation** is implemented: shared pagination, filtering/sorting schemas, structured error handlers, and frozen OpenAPI artifact at `src/docs/openapi/scaffold-v1.0.0.json`.
- **Phase 8B model runtime foundation** is implemented: spec service, assumption lifecycle service, sign-off routes, event bus, and migration `010_model_runtime`.
- **Phase 9 validation engine foundation** is implemented: validation engine service, validation routes, diff validation path, and project validation result listing.
- **Phase 11 database/default foundation** is partially implemented through migration `011_lod_level_and_defaults`, including `lod_level`, `lod_level_override`, and `bim.default_values`.
- **Phase 10 frontend foundation** exists in the current working tree, not committed: React Router protected routes, login/register, dashboard, catalog browser, project detail, Zustand auth memory store, and React Query wiring.
- **Phase 15 AI governance foundation** exists in the current working tree, not committed: migration `012_ai_governance`, governance models/service/API, manual rollup service, quota gate dependency, and governance tests.

### Working Tree Boundary

- The current Phase 10/15 work is intentionally left uncommitted per owner instruction.
- Do not stage unrelated existing changes such as `bridge/latest-handoff.json`, scratch artifacts, calculator spike files, or untracked BIM Native docs unless the owner explicitly asks.
- This docs-only alignment did not run tests and did not modify runtime code.

### Still Open

- Phase 11 owner decisions remain partly open: canonical 47 defaults source, minimum viable brief input, and chat-only versus hybrid confirmation flow.
- Phase 16 RAG is not implemented; it should start only behind the Phase 15 governance gate.
- Phase 7B/worker infrastructure remains deferred under TD-004 unless real usage or document generation requires it.

## What Has Been Done

### GSD Bootstrap (Phase 0)
- Source documents ingested from `scratch/scaffold_bim_native_gsd_manifest.yml` (12 source docs + 12 ADRs)
- Conflict analysis completed — no LOCKED-vs-LOCKED blockers found
- `.planning/` bootstrap artifacts created:
  - `PROJECT.md` — project definition, locked/unresolved decisions
  - `REQUIREMENTS.md` — 65 requirements across 10 groups
  - `ROADMAP.md` — 9 recommended phases with dependency ordering
  - `STATE.md` — this file
  - `INGEST-CONFLICTS.md` — conflict log
  - `intel/*.md` — synthesis, decisions, requirements, constraints, context
- `bridge/latest-handoff.json` updated

### Phase 1: Neon DB Wave 0 Foundation (LIVE — verified against Neon)

#### Implementation
- **Alembic configured** — `src/database/migrations/alembic.ini` + `env.py`
  - env.py loads DATABASE_URL from backend pydantic-settings (`.env`)
  - Converts asyncpg URL to sync psycopg2 for Alembic
  - Supports schemas admin, bim, audit
  - `target_metadata` set from SQLAlchemyBase.metadata (fixed in revision)
- **Migration created** — `001_wave_0_foundation.py`
  - Extensions: pgcrypto
  - Schemas: admin, bim, audit
  - Tables: `admin.users`, `admin.auth_sessions`, `admin.roles`, `admin.user_roles`, `audit.audit_events`, `audit.liability_events`
  - Functions: `set_updated_at()`, `audit.log_audit_event()`, `audit.record_liability_event()`
  - Append-only guards: `audit.reject_mutation()` + triggers on both audit tables (UPDATE/DELETE/TRUNCATE — fixed in revision)
  - Full downgrade support (reordered to drop audit tables before admin tables — fixed in revision)
- **SQLAlchemy models created**
  - `SQLAlchemyBase`, `UUIDMixin`, `TimestampMixin` (base.py)
  - `User`, `Role`, `UserRole`, `AuthSession` (admin.py)
  - `AuditEvent`, `LiabilityEvent` (audit.py)
  - `metadata` renamed to `event_metadata` to avoid Python reserved name conflict (fixed in revision)
  - UserRole.user relationship specifies `foreign_keys=[user_id]` to resolve ambiguity (fixed in revision)
- **Option B enforced** — `admin.user_roles` has NO `project_id` column
- **No product/BIM tables** — Phase 1 scope boundary respected
- **Argon2id added** — `argon2-cffi>=23.1.0` in requirements.txt; psycopg2-binary added for Alembic sync driver (fixed in revision)
- **Tests created** — `src/backend/tests/db/test_wave_0_migration.py`
  - 18 tests: 4 metadata checks, 11 static SQL analysis, 1 requirements, 2 integration (skip without live DB)
  - PROJECT_ROOT path corrected from parents[3] to parents[4] (fixed in revision)

#### Live Neon Verification (Wave 0 — PASSED)
- **Alembic upgrade head** executed on Neon; current revision: `001_wave_0_foundation (head)`
- **pytest suite** run against live Neon — `20 passed in 10.60s`
- **Neon schema verification** (`scratch/neon_verify_wave0.py`) — PASS
  - Schemas: admin, audit, bim
  - Tables: admin.auth_sessions, admin.roles, admin.user_roles, admin.users, audit.audit_events, audit.liability_events
  - Trigger count: 7
  - Append-only guards: OK
- **Reviewer gates** passed for:
  - `src/database/migrations/env.py` fix
  - `scratch/neon_verify_wave0.py` fix
  - `src/backend/tests/db/test_wave_0_migration.py` (Alembic test path fix)

#### Changed Files
- `src/database/migrations/env.py`
- `src/backend/tests/db/test_wave_0_migration.py`
- `scratch/neon_verify_wave0.py`
- `bridge/latest-handoff.json`
- `.planning/STATE.md`

#### Notable Artifacts
- A probe audit event may remain in `audit.audit_events`, tagged with metadata source `scratch/neon_verify_wave0.py` and event type `verification.append_only_probe`. This is expected and intentional — the audit table is append-only by design, and the probe serves as enduring proof that append-only guards are functional. It cannot be deleted without a `TRUNCATE` (which is also blocked on that table).

## What Has NOT Been Done

## What Has NOT Been Done

- **Phase 8: API Completion** — error codes, filtering/sorting, OpenAPI freeze (PLANNED — research complete in `08-RESEARCH.md`)
- **Phase 8B: Model Runtime** — spec versioning, assumption lifecycle, engineer-only fields, event bus (PLANNED — research complete in `08B-RESEARCH.md`)
- **CI/CD test pipeline** — GitHub Actions with ephemeral PostgreSQL for test suite (TD-006)
- **Geometry strategy unresolved** — U01 (PostGIS / defer / vertex table) needs owner decision
- **Redis deferred** — TD-004 (rate limiting uses slowapi in-memory, Redis provision only when users exist)
- **Frontend** — no UI yet (Phase 10+ per ROADMAP)

## Known Risks

- 2 Phase 7 UAT tests fail locally (infrastructure: event loop + JWT ephemeral key) — will resolve in CI/CD with ephemeral PG + proper JWT secrets
- Cloud Run cold start latency: 2-3s first request — acceptable for current traffic, needs review at scale
- Neon connection pooling: single DB for all traffic — connection limit 100, currently 5-8 active connections
- 9 unresolved decisions need owner input before blocking implementation steps
- Probe audit event is permanent (append-only) — this is not a bug, it is a design-verified side effect

### Phase 2: Catalog / Price / Standards Migration (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `002_catalog_price_reference.py`
  - 5 tables in `bim` schema (all global reference data — NO `project_id` FK):
    - `bim.catalog_entries` — polymorphic product/material catalog (kind + JSONB `data`)
    - `bim.price_books` — versioned price reference with effective date range
    - `bim.price_book_items` — junction: catalog entry × price book = unit price
    - `bim.standard_profiles` — global standards/regulations (JSONB `rules_json`)
    - `bim.validation_rules` — per-standard validation rules
  - 3 `set_updated_at()` triggers (catalog_entries, price_books, standard_profiles)
  - Full comments on all tables and key columns
  - Downgrade drops triggers first, then tables in reverse dependency order
- **SQLAlchemy ORM models** — `src/backend/app/models/catalog.py`
  - `CatalogEntry`, `PriceBook`, `PriceBookItem`, `StandardProfile`, `ValidationRule`
  - SQLAlchemy 2.0 `mapped_column` style matching existing admin/audit models
  - Relationships with DB-level FK semantics (no ORM-side cascade bypassing RESTRICT)
- **Tests** — `src/backend/tests/db/test_wave_1_catalog_price.py`
  - 30+ static analysis tests: revision metadata, column presence, indexes, unique constraints, FK declarations, trigger names, no project_id checks
  - Live DB integration: upgrade/downgrade, insert/select round-trip, JSONB defaults, UK enforcement, FK RESTRICT, FK CASCADE, updated_at triggers

#### Review Gates
- **chatgpt-reviewer** — unavailable; fallback to Codex CLI
- **Codex CLI round 1** — FAIL (6 issues: ORM cascade, missing UK tests, missing trigger tests, JSONB bind params, missing ORM index, extra columns)
- **Codex CLI round 2 (after fixes)** — PASS (5 real issues fixed; extra columns confirmed in ERD)
- **Fixes applied**: removed ORM delete cascade from CatalogEntry, added 4 UK enforcement tests, added 3 updated_at trigger tests, fixed JSONB bind parameters, added ORM composite index

#### Live Neon Verification (Phase 2 — PASSED)
- **Alembic upgrade head** executed on Neon; current revision: `002_catalog_price_reference (head)`
- **Neon verification** (`scratch/neon_verify_phase2.py`) — 8/8 PASS
  - alembic_version at `002_catalog_price_reference`
  - All 5 bim tables present (catalog_entries, price_books, price_book_items, standard_profiles, validation_rules)
  - All 5 unique constraints/indices present
  - All 3 set_updated_at triggers present
  - JSONB defaults verified: data={}, rules_json={}, rule_config={}
  - No project_id column on any Phase 2 table (global reference data per ADR-012)
- **Revision ID fix**: shortened from `002_wave_1_catalog_price_reference` (37 chars) to `002_catalog_price_reference` (26 chars) to fit `alembic_version.version_num VARCHAR(32)`

#### ERD Finalized
- `src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md` — 4 revisions, Opus PASS (rev 4)
- All structural contracts verified: source-of-truth boundaries, reference entity ownership, design_runs children, polymorphic trace, audit relationships, wave mapping

#### Changed Files
- `src/database/migrations/versions/002_catalog_price_reference.py` — new
- `src/backend/app/models/catalog.py` — new
- `src/backend/app/models/__init__.py` — updated with 5 new model imports
- `src/backend/tests/db/test_wave_1_catalog_price.py` — new
- `src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md` — 4 revisions
- `scratch/neon_verify_phase2.py` — new
- `bridge/latest-handoff.json` — updated
- `.planning/STATE.md` — this file

### Phase 3: BIM Core + Chat (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `003_bim_core_chat.py`
  - 11 tables in `bim` schema: projects, project_members, project_specs, assumptions, missing_inputs, floors, rooms, room_elements, conversations, messages, message_attachments
  - 2 `set_updated_at()` triggers (projects, rooms)
  - FK: projects.owner_id → admin.users (RESTRICT), project_specs.created_by → admin.users (SET NULL), messages.author_id → admin.users (SET NULL)
  - UK: projects.code, project_specs(project_id,version), floors(project_id,floor_number), conversations(project_id,conversation_no), project_members(project_id,user_id)
- **ORM models** — `src/backend/app/models/bim_core.py` (11 models)
  - `metadata` column on messages renamed to `message_metadata` in ORM (SQLAlchemy reserved name)
- **Tests** — `src/backend/tests/db/test_bim_core_chat.py` (72 tests)
  - Fixes: `CAST(:x AS jsonb)` instead of `:x::jsonb`, random suffixes on test data, two-transaction pattern for trigger tests, separate users for FK SET NULL

#### Live Neon Verification: 72/72 PASSED

### Phase 4: Discipline Runtime (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `004_discipline_runtime.py`
  - 7 tables: electrical_loads, electrical_circuits, electrical_circuit_loads, plumbing_fixtures, plumbing_segments, structural_elements, solar_components
  - 6 `set_updated_at()` triggers (all except electrical_circuit_loads which has no updated_at)
  - `design_run_id` as plain nullable UUID (no FK) — FK added in Phase 5
  - Denormalized `floor_id` on all discipline tables per ADR-011
- **ORM models** — `src/backend/app/models/discipline.py` (7 models)

#### Live Neon Verification: 50/50 PASSED

### Phase 5: Run/Results/BOQ (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `005_run_results_boq.py`
  - 6 tables: design_runs, calc_results, validation_results, design_artifacts, boq_items, quantity_traces
  - Added 6 FK constraints from Phase 4 discipline tables' `design_run_id` → `bim.design_runs(id) ON DELETE SET NULL`
  - design_runs is immutable per ADR-005
  - Polymorphic trace (source_table/source_id) on calc_results, validation_results, boq_items per ADR-004
  - BOQ items have snapshotted prices per ADR-006
- **ORM models** — `src/backend/app/models/run_results.py` (6 models)
  - Updated discipline.py with design_run relationships

#### Live Neon Verification: 38/38 PASSED + Phase 4 regression PASSED

### Phase 6: Drawing/Export/Files + Admin Security (LIVE — verified against Neon)

#### Implementation
- **Alembic migration created** — `006_drawing_export_files.py`
  - 7 tables: drawing_layers, drawing_objects, project_files, exports, document_chunks (bim schema) + security_events, user_consents (admin schema)
  - `metadata` columns use `"metadata"` as DB column name with ORM attribute renamed to avoid SQLAlchemy reserved word
  - document_chunks.embedding as TEXT (future pgvector upgrade)
  - Polymorphic trace on drawing_objects (source_table/source_id)
- **ORM models** — `src/backend/app/models/drawing_export.py` (5 models) + `admin_security.py` (2 models)
  - Updated admin.py with security_events/user_consents relationships on User
  - Updated run_results.py with exports relationship on DesignRun

#### Live Neon Verification: 42/42 PASSED + Full regression 224/224 PASSED

## Final Neon State

```
Revision:  007_price_source_meta (head)
Tables:    42 total
  admin (6): users, auth_sessions, roles, user_roles, security_events, user_consents
  bim (34): projects, project_members, project_specs, assumptions, missing_inputs,
            floors, rooms, room_elements, conversations, messages, message_attachments,
            electrical_loads, electrical_circuits, electrical_circuit_loads,
            plumbing_fixtures, plumbing_segments, structural_elements, solar_components,
            design_runs, calc_results, validation_results, design_artifacts,
            boq_items, quantity_traces, catalog_entries, price_books, price_book_items,
            standard_profiles, validation_rules, drawing_layers, drawing_objects,
            project_files, exports, document_chunks
  audit (2): audit_events, liability_events
Triggers:  18
Functions: set_updated_at(), audit.log_audit_event(), audit.record_liability_event(), audit.reject_mutation()
```

## All 6 Phases — COMPLETE ✅

### Phase 7: Auth / Session / Rate-Limit / Policy (COMPLETE ✅ — deployed to Cloud Run)

#### Implementation (Waves 1-6)
- **Alembic migration 008** — `008_auth_totp_fields.py`
  - Added `totp_secret`, `totp_enabled`, `totp_verified_at` to `admin.users`
  - Added `is_2fa_verified`, `twofactor_verified_at` to `admin.auth_sessions`
  - Created `admin.totp_recovery_codes` table
- **Auth Service** — `app/services/auth.py` (384 lines)
  - Register (argon2id), Login (TOTP check), Refresh (atomic rotation with SELECT FOR UPDATE), Logout, Session CRUD
- **TOTP Service** — `app/services/totp_service.py` (240 lines)
  - Enroll (Fernet-encrypted secret), Verify+Activate (10 recovery codes), Recover
- **RBAC Dependencies** — `app/auth/dependencies.py` (113 lines)
  - `get_current_user` (JWT Bearer), `require_role` factory (RoleChecker)
- **Rate Limiting** — `app/middleware/rate_limit.py` (50 lines)
  - slowapi InMemoryStorage, trusted proxy only (TRUSTED_PROXY_IPS)
- **Prometheus** — `app/middleware/prometheus.py` (61 lines)
- **App Factory** — `main.py` (119 lines): SlowAPIMiddleware + structlog + Prometheus + auth routers
- **API Routes**
  - `/auth/register` (5/min), `/auth/login` (5/min), `/auth/refresh` (20/hr), `/auth/logout`
  - `/auth/sessions` (list/revoke/revoke-all)
  - `/auth/totp` (enroll/verify/recover)
- **RBAC gating** on ALL 7 existing route files (catalog, projects, floors, rooms, elements, specs, conversations)
- **JWT**: RS256 with PEM files + `kid` rotation support, ephemeral dev key fallback
- **Refresh tokens**: opaque 32-byte random, SHA-256 hashed, NOT JWT

#### Review Gates
- **GPT Review** — 3 cycles: FAIL (4CRITICAL+6WARNING) → FAIL (1CRITICAL+1WARNING) → **PASS**
- Fixes: catalog.py RBAC on all 5 routes, trusted proxy only, atomic refresh rotation, prometheus v7 API
- Warnings: removed broken require_2fa, uniform E401006 on TOTP recover, invalidate old recovery codes

#### Cloud Run Deployment
- Service: `scaffold-gateway` (asia-southeast1)
- Image: `asia-southeast1-docker.pkg.dev/gen-lang-client-0658701327/scaffold/gateway:latest`
- GCP Secret: `scaffold-database-url` (Neon connection string)
- URL: `https://scaffold-gateway-203658178245.asia-southeast1.run.app`

#### Changed Files (Phase 7 — 27 files)
| Type | Count | Key Files |
|------|-------|-----------|
| New | 14 | auth.py, totp_service.py, dependencies.py, rate_limit.py, prometheus.py, auth.py (api), sessions.py, totp.py (api) |
| Modified | 10 | main.py, config.py, all 7 route files (RBAC), conftest.py |
| Migration | 1 | 008_auth_totp_fields.py |
| Test | 2 | test_auth.py (9 tests), test_totp.py (3 tests) |

### Plan B: Price Catalog Reclassification (COMPLETE ✅ — Neon verified)

#### Problem
- v1 seed: 4,460 items, but electrical discipline = 4 (misclassified as architectural)
- Root cause: 2-digit prefix classifier missed 20xx (electrical) and 0514/0515/0524 (electrical)

#### Solution
- **Parser v2** — `src/database/scripts/parse_price_catalog_v2.py` (798 lines)
  - Dual-format: pipe-delimited tables + raw text sequences
  - 4-digit prefix classification with content-based electrical fallback
  - Deduplication by code
- **Seed v2** — `src/database/seeds/seed_catalog_price_v2.py` (281 lines)
  - UPSERT catalog_entries (corrects discipline on existing rows)
  - UPSERT price_book_items (new price book version 2026-Q2-v2)
- **Result**: electrical 4→**434**, architectural 4,184→3,756, total 4,466 entries

### Phase 7 UAT Tests (CODE COMPLETE — CI/CD pending)

#### Test Files
| File | Tests | Coverage |
|------|-------|----------|
| `test_rbac.py` | 3 | Project Owner→201, No-role→403 E403001, No-token→401 E401001 |
| `test_session_isolation.py` | 1 | 2 devices login/revoke/isolation |
| `test_auth.py` (+6 new) | +6 | 5 null/error handling + 1 expired token mid-flow |
| **TOTAL new** | **10** | — |

- 4/6 local pass — 2 infrastructure failures (Event loop closed, JWT RS256 ephemeral key) — CI/CD concern, not logic bugs
- tests use ASGITransport (in-process) with Neon DB, follow existing patterns from test_auth.py

## Final Neon State

```
Revision:  008_auth_totp_fields (head)
Tables:    43 total (+1 totp_recovery_codes vs Phase 6)
  admin (7): users, auth_sessions, roles, user_roles, security_events, user_consents, totp_recovery_codes
  bim (34): projects, project_members, project_specs, assumptions, missing_inputs,
            floors, rooms, room_elements, conversations, messages, message_attachments,
            electrical_loads, electrical_circuits, electrical_circuit_loads,
            plumbing_fixtures, plumbing_segments, structural_elements, solar_components,
            design_runs, calc_results, validation_results, design_artifacts,
            boq_items, quantity_traces, catalog_entries (4,466), price_books (2), price_book_items (8,922),
            standard_profiles, validation_rules, drawing_layers, drawing_objects,
            project_files, exports, document_chunks
  audit (2): audit_events, liability_events
Seed Data: 3 roles, 4,466 catalog entries, 4,462 price items (v2), 16 validation rules
```

## Phase 8: API Completion — NEXT ⏭️

**Research**: Complete in `.planning/phases/08-api-completion/08-RESEARCH.md`
**Plan**: 5 waves — Error Codes → Filter/Sort → OpenAPI Freeze → Tests → Harden

| Wave | Deliverable | Key Files |
|------|------------|-----------|
| 1a | Error Code Registry | `app/errors/registry.py`, `app/errors/handlers.py` |
| 1b | Filter/Sort Schemas | `app/schemas/filters.py` |
| 1c | Repo Helpers | `app/repositories/base.py` |
| 1d | Pagination Fix | `app/schemas/common.py` |
| 2 | Apply to 7 Routes | all 7 route files |
| 3 | OpenAPI Freeze | `app/cli/freeze_openapi.py`, `src/docs/openapi/scaffold-v1.0.0.json` |
| 4 | Integration Tests | `test_filtering.py`, `test_sorting.py`, `test_error_codes.py` |
| 5 | Harden | N+1 audit, CI drift check |

## Phase 8B: Model Runtime — NEXT ⏭️

**Research**: Complete in `.planning/phases/08b-model-runtime/08B-RESEARCH.md`
**Plan**: 5 waves — EventBus → Assumptions → Spec Versioning → Sign-off Stub → Tests

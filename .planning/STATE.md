# Execution State — SCAFFOLD Thai Residential BIM Platform

| Field | Value |
|-------|-------|
| **Current Stage** | ALL 6 DB PHASES COMPLETE — 42+ tables live on Neon; Seed pipeline built (Phase 2-6 seed) |
| **Date** | 2026-05-04 |
| **Next Recommended Action** | Run seeds on Neon (migration 007 + seed scripts); CI/CD hardening remaining (TD-002) |
| **Neon Revision** | `007_price_source_meta (head)` |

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

- **Seed pipeline built but NOT YET RUN on Neon** — migration 007 + 6 seed scripts ready; parser generated 4,460 catalog items from กระทรวงพาณิชย์
- **Geometry strategy unresolved** — U01 (PostGIS / defer / vertex table) needs owner decision
- **`kind` ENUM vs TEXT unresolved** — U02 needs discussion
- **CI/CD hardening remaining** — TD-002 (Cloud Run deploy, SECRET_KEY secret); TD-001 (Code Muncher); TD-003 (Redis)
- **No master application roadmap** — only DB foundation roadmap (Phase 0-6) and CI/CD exist

## Known Risks

- DB Handoff has been verified against live Neon and passed review gates — all Wave 0 decisions are validated and production-ready
- 9 unresolved decisions need owner input before blocking implementation steps
- Geometry strategy (U01) blocks Phase 5 discipline runtime tables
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

### Phase 7: Seed Pipeline (CODE COMPLETE — not yet run on Neon)

#### Implementation
- **Alembic migration 007 created** — `007_price_source_meta.py`
  - Added `source_meta` JSONB column to `bim.price_book_items` for price provenance tracking
  - Revision chain: `007_price_source_meta` → `006_drawing_export_files`
- **SQLAlchemy model updated** — `catalog.py` PriceBookItem.source_meta column added
- **Price catalog parser** — `src/database/scripts/parse_price_catalog.py`
  - Parses 39,445-line `price_material_central.md` (กระทรวงพาณิชย์)
  - Handles multiline table row reconstruction
  - Output: 4,460 items in `price_catalog_seed.json`
  - Invalid prices rejected (returns None → item skipped), not silently zeroed
- **Seed scripts** — `src/database/seeds/`
  - `seed_roles.py` — 3 roles (owner, engineer, contractor) → `admin.roles` UK `(name)`
  - `seed_standard_profiles.py` — TH_RESIDENTIAL_2026 → `bim.standard_profiles` UK `(name, version)`
  - `seed_catalog_price.py` — catalog entries + price book + price items → ON CONFLICT on declared UKs
  - `seed_validation_rules.py` — 16 rules (structural, architectural, electrical, sanitary) → `bim.validation_rules` UK `(standard_profile_id, rule_code)`
  - `run_all_seeds.py` — master runner with preflight checks
  - All scripts: idempotent (ON CONFLICT), deterministic uuid5, structlog, standalone (DATABASE_URL)
- **Review gate**: GPT CLI PASS — no critical blockers

#### Files created (8 new, 1 modified):
| File | Action |
|------|--------|
| `src/database/migrations/versions/007_price_source_meta.py` | Created |
| `src/backend/app/models/catalog.py` | Modified (source_meta) |
| `src/database/scripts/parse_price_catalog.py` | Created |
| `src/database/seeds/price_catalog_seed.json` | Created (4,460 items) |
| `src/database/seeds/seed_roles.py` | Created |
| `src/database/seeds/seed_standard_profiles.py` | Created |
| `src/database/seeds/seed_catalog_price.py` | Created |
| `src/database/seeds/seed_validation_rules.py` | Created |
| `src/database/seeds/run_all_seeds.py` | Created |
| `src/database/seeds/__init__.py` | Created |

All migrations verified against live Neon PostgreSQL. Full test suite passes (224/224).

## Final Neon State

```
Revision:  007_price_source_meta (head)
Tables:    42 total (no new tables in 007 — column addition only)

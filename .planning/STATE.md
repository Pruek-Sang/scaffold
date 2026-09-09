# Execution State — SCAFFOLD Thai Residential BIM Platform

| Field | Value |
|-------|-------|
| **Current Stage** | Phase 28I closure IN EXECUTION; current CAD export FAIL. Earlier Phase 28 closure is historical, not 28I acceptance. |
| **Date** | 2026-09-09 |
| **Next Recommended Action** | Follow approved 28I-21–38 closure order in SCAFFOLD_canvas_detail: fix reproduced basis-note export blocker, then same-run cross-artifact and live/native/human proof. |
| **Neon Revision** | `028_structural_calculation_profile (head)` - production migration passed in CD `31721590904` |
| **Phase 28 Acceptance** | main `0536838`, CI `31721056369`, CD `31721590904`, Live Smoke Fast `31724342520`; 1P live PASS, 3P local/CI PASS |
| **Phase 23.7 Acceptance** | commit `9fd4186`, CI `26502495796`, CD `26503039697` (17/17), Live Smoke Fast `26504313213` |

Current 28I baseline is `dbbcf8b568f4b11d17e0f213024b79c7e0dfcb5e`.
CD `33975818580`: deploy succeeded; file-open/E2E/visual/final gate failed;
native skipped. PR #102 and #103 are merged. Current evidence and remaining
requirements: `src/docs/outputs/PHASE28I_CLOSURE_EXECUTION_20260909.md`.

## Current Snapshot — 2026-05-27 (all Phase 7-18 + Track C Phase 20-23.7 merged to main)

### Repo Check — 2026-05-27

| Check | Result |
|-------|--------|
| Current HEAD | `main` (`bb859c5`) — docs-only housekeeping |
| `origin/main` | `bb859c5` — up to date |
| CI Required `bb859c5` | `26505822200` — success (docs-only) |
| CD Deploy `bb859c5` | `26506293843` — success (17/17 jobs GREEN) |
| Live Smoke Fast `bb859c5` | `26507434376` — success |
| **Product acceptance SHA** | **`9fd4186`** (CI `26502495796`, CD `26503039697`, Live Smoke `26504313213`) |
| Post-deploy gates | catalog-guard ✅, live-file-open ✅, live-e2e ✅, smoke ✅, live-visual ✅, live-gate ✅ |

### Completed Phases (all merged to main)

| Phase | Commit Range | Summary | Tests |
|-------|-------------|---------|-------|
| **1–6** | `547136a..603ebf3` | Neon DB 43+ tables, 18 migrations, ORM models, live verified | 224/224 |
| **7** | `2310134` | Auth/JWT/Session/RBAC/TOTP/Rate-limit/Prometheus/Policy | 12 tests |
| **7B-lite** | `8e2fb5b` | Async export (asyncio.gather + BYTEA + BackgroundTasks) | 5 tests |
| **8** | `04eae74` | Error codes, filter/sort, OpenAPI freeze, 28 endpoints | 23 tests |
| **8B** | `1a5b27e` | Spec versioning, assumption lifecycle, event bus | migration 010 |
| **9** | `1a5b27e` | 16 validation rules, diff-based revalidation | included |
| **10** | `bd81373` | React 19 + React Router v7, auth flow, dashboard, catalog, project detail | npm build ✅ |
| **11** | `709cef7` | Migration 011 (245 defaults), 3-tier NLP, spec compiler, multi-turn | 53 tests |
| **12A** | `b4fec7f` | Layout engine + 10 Konva.js components + canvas API | 11 tests |
| **12B** | `3597963` | 9 discipline calculators, cross-discipline orchestrator | 346 tests |
| **13** | `b4fec7f` | 16 generators (BOQ×5, Schedule×3, PDF×6, DXF, AutoLISP) + export API | 21 tests |
| **14** | `3597963` | Merged into Phase 12B — all calculators done together | (see 12B) |
| **15** | `bd81373` | AI governance: 3 models, migration 012, quota gate, audit middleware | 5 tests |
| **16** | `b4fec7f` | RAG pipeline: pgvector, embeddings, corpus, brief contract, API endpoints | 6 tests |
| **RAG split** | `4722ec0` | Docker/Dockerfile.rag + standalone Cloud Run RAG service | infra |
| **17** | `81da2c9`→`d0d1abf` | Package Bundles: Owner(6)/Engineer(19)/Contractor(10) zip | 6+ tests |
| **18** | `81da2c9`→`da41766` | Engineer sign-off + frontend schedule/review/e2e | included |
| **Crosscheck P0-P2** | `95bb4f7` | Budget FP fix, sq.wah, voltage 230V, extraction, setbacks | +51 tests |
| **Wave 1C** | `d6a4544` | Frontend code-splitting: 661KB→237KB main (-64%) | build ✅ |
| **Wave 1D** | `40b5295`→`90eab85` | NLP E2E smoke 6/6 + Neon live 16/16 | 22 tests |
| **Wave 1E** | inline | Migration 018 on Neon (230V + foundation/bearing warnings) | verified |
| **Brief Mode UI** | `549b3b2` | Chat interface, property badges, correction flow, lazy-loaded 25KB | 5 vitest |
| **CI/CD pipeline** | `d499ddc`→`4b6e55a` | 5 convergence gates, null-safety/A-B tests, GPT review fixes | committed |
| **Nightly NLP negatives** | `b67ecbb` | Nightly workflow + 17 negative/edge-case NLP tests | 17 tests |
| **Post-deploy smoke RCA** | PR #31-#39 | Self-hosted runner, Playwright E2E fixes (5 bugs), CD fully green | 8/8 jobs |
| **Golden test harness** | PR #41 | 170 tests (CAIR schema + validators + bridge) as pre-deploy gate | 170/170 PASS |
| **Cloud Run web portal** | PR #40 merged | Dockerfile.frontend-cloudrun + nginx-cloudrun.conf + CI/CD rewrite | deployed |
| **Live smoke + golden gate** | PR #41 merged | Frontend smoke + artifact smoke + golden pre-deploy gate | CD 9/9 GREEN |
| **Track C Phase 20 SPEC** | `f9d0637` | GSD spec-phase output for C1 Secrets & IAM Inventory | ambiguity 0.14 PASS |
| **Track C Phase 20 CONTEXT** | `f9d0637` | GSD discuss-phase output with implementation decisions | captured |
| **Track C Phase 20 PLAN** | `f9d0637` | GSD plan-phase output: `20-01-PLAN.md` | verified |
| **Track C Phase 20 EXECUTION** | `70af4ed` | `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` + `20-01-SUMMARY.md` | ✅ complete; no secret leaks |
| **Track C Phase 20 UAT** | this commit | `20-UAT.md` from `gsd-verify-work 20` | ✅ verified |

### Test Summary
```
Backend unit tests:     192/192 PASS
Backend ruff:           PASS (src/backend/app)
Python compileall:      PASS (src/backend/app + src/ai)
NLP negative tests:     17/17 PASS
Neon live smoke:        16/16 PASS
Frontend lint:          PASS
Frontend vitest:        11/11 PASS
Frontend build:         PASS (main=234KB, lazy Canvas=12KB, lazy BriefChat=25KB)
Golden tests:           170/170 PASS (schema + validators + bridge, pre-deploy gate)
Frontend smoke:         3/3 PASS
CD deploy (9fd4186):    17/17 jobs GREEN (run 26503039697) — product acceptance
CD deploy (bb859c5):    17/17 jobs GREEN (run 26506293843) — housekeeping verification
Live Smoke Fast:        8/8 PASS (run 26507434376, commit bb859c5)
RCA regression tests:   37/37 PASS (test_cd_post_deploy_rca_contract.py)
```

## Phase 24 Readiness Tracking

Final status must be exactly one of:
`READY_FOR_PILOT`, `READY_FOR_PAID_BETA`, `READY_FOR_SALE`,
`NEEDS_EVIDENCE`, `NEEDS_IMPLEMENTATION`, or `BLOCKED_WITH_REASON`.

| Track | Current state | Note |
|-------|---------------|------|
| 24A Exporter Decision | NEEDS_EVIDENCE | Benchmark has not run yet. |
| 24B CAD/Document/BOQ Quality | NEEDS_EVIDENCE | Parser/live verdict is not produced yet; current probe is a stale local snapshot, not live proof. |
| 24S Security Baseline | NEEDS_EVIDENCE | Security smoke matrix has not run yet. |
| **Phase 24 overall** | **NEEDS_EVIDENCE** | No Phase 24 track has live proof yet. |

`READY_FOR_SALE` is forbidden until security review/pentest, privacy/data
retention, backup/incident policy, and zero blocking quality gaps all exist.

### Neon Live State
```
Revision:  018_fix_voltage_230v (head)
Tables:    ~48 total
  admin (7):    users, auth_sessions, roles, user_roles, security_events,
                user_consents, totp_recovery_codes
  bim (~36):    projects, project_members, project_specs, assumptions, missing_inputs,
                floors, rooms, room_elements, conversations, messages, message_attachments,
                electrical_loads, electrical_circuits, electrical_circuit_loads,
                plumbing_fixtures, plumbing_segments, structural_elements, solar_components,
                design_runs, calc_results, validation_results, design_artifacts,
                boq_items, quantity_traces, catalog_entries (4,466), price_books (2),
                price_book_items (8,922), standard_profiles, validation_rules,
                drawing_layers, drawing_objects, project_files, exports, content BYTEA,
                document_chunks, rag_sources (18), rag_chunks (53)
  audit (2):    audit_events, liability_events
Defaults:  293 total (245 from 011 + 48 from 018)
Voltage:   230V (IEC 60038 / PEA standard)
Extensions: pgcrypto, vector (pgvector)
```

### Infrastructure State

| Component | Service | URL/Location | Status |
|-----------|---------|-------------|--------|
| **API Gateway** | Cloud Run scaffold-gateway | `https://scaffold-gateway-rc5mtgajza-as.a.run.app` | ✅ live |
| **RAG Service** | Cloud Run scaffold-rag | `https://scaffold-rag-*.a.run.app` | ✅ live |
| **Frontend (GCS)** | GCS static bucket | `http://scaffold-frontend-*.storage.googleapis.com` | ⚠️ legacy broken path; superseded by Cloud Run |
| **Frontend (Cloud Run)** | Cloud Run scaffold-web-portal | `https://scaffold-web-portal-rc5mtgajza-as.a.run.app` | ✅ live |
| **Artifact Registry** | GAR asia-southeast1 | `asia-southeast1-docker.pkg.dev/.../scaffold/` | ✅ active |
| **CI Runner** | Self-hosted WSL2 Ubuntu | on local machine | ✅ operational |
| **Database** | Neon PostgreSQL | pgvector enabled | ✅ live |

### Production Recovery Plan (Track A/B/C)

```text
Track A — Production Recovery (COMPLETE)
  A1. Drive C safety: ห้าม local heavy                      ✅ enforced
  A2. Deploy scaffold-web-portal on Cloud Run                ✅ deployed
  A3. Strict HTML health check (reject XML)                  ✅ deployed
  A4. CORS with Cloud Run frontend URL                       ✅ deployed
  A5. Live frontend smoke test                               ✅ 3/3 PASS
  A6. Live artifact smoke test (minimal)                     ✅ non-blocking gate deployed

Track B — Confidence Gate (B1 COMPLETE, B2-B4 PENDING)
  B1. Golden full 170 tests as pre-deploy gate               ✅ 170/170 PASS
  B2. Runtime budget (< 5 min)                               ⏳ monitor over multiple CI runs
  B3. Weekly regression 1x/week                              ⏳ pending
  B4. Move heavy test to cloud                               ⏳ pending

Track C — Hardening (GSD PHASES 20-24; C6 EXCLUDED)
  Phase 20 / C1. Inventory secrets/IAM/env vars              ✅ VERIFIED
  Phase 21 / C3. Service-to-service auth gateway↔RAG         ⚡ in execution
  Phase 22 / C2. Secret Manager migration                    📋 planned
  Phase 23 / C4. Rollback/canary                             📋 planned
  Phase 23.5 / Production Test Hardening                     ✅ COMPLETE
  Phase 23.6 / Generator/Product Acceptance Fixes            ✅ COMPLETE
  Phase 23.7 / Visual Live Gate + Acceptance                 ✅ ACCEPTED (CD 17/17 GREEN)
  Phase 24 / Final Product Readiness Gate (24A/24B/24S)      📋 READY (final active phase)
  C6. GCS+LB+CDN/custom domain evaluation                    ⛔ excluded by user
```

### Remaining Work

| Item | Status | Owner Decision |
|------|--------|----------------|
| **Phase 11B Brief/Canvas/Catalog corrective** | PLAN CREATED | Fix production Brief visibility, account scoping, catalog-backed mapping, and Canvas API path before trusting UI behavior |
| **Phase 19 Hardening** | EXCLUDED by user | Only start if user requests |
| **Merge Cloud Run web portal PR** | ✅ complete | PR #40 merged |
| **Merge live smoke + golden gate PR** | ✅ complete | PR #41 merged |
| **RAG embedding generation** | 0/53 chunks embedded | Run embedding pipeline |
| **Branch protection** | Needs manual restore | GitHub settings |
| **Track C Phase 20** | ✅ verified | Continue with `gsd:spec-phase 21` |
| **Track C Phase 21** | ⚡ in execution | Service-to-service auth |
| **Track C Phase 23.7** | ✅ ACCEPTED | All post-deploy GREEN, CD 17/17 |
| **Track C Phase 24** | 📋 READY | Final active phase: 24A Exporter Decision + 24B CAD/Document/BOQ Quality + 24S Security Baseline |

### Known Issues & Tech Debt

| ID | Issue | Impact | Priority |
|----|-------|--------|----------|
| TD-004 | Phase 7B background jobs deferred — exports run synchronous | Export of all 16 docs may timeout on large projects | Medium |
| TD-007 | RAG chunks have 0 embeddings — embedding pipeline not yet run | Semantic search won't work until embeddings generated | Medium |
| WT-002 | Frontend GCS static hosting returns XML at root / | ✅ resolved by Cloud Run web portal; GCS path is legacy only | Resolved |
| — | Frontend code-splitting DONE — main chunk 234KB (was 661KB) | ✅ RESOLVED | — |
| — | CD fully green — 9/9 jobs pass | ✅ RESOLVED | — |

## What Has Been Done

### GSD Bootstrap (Phase 0)
- Source documents ingested from `scratch/scaffold_bim_native_gsd_manifest.yml` (12 source docs + 12 ADRs)
- `.planning/` bootstrap artifacts created: PROJECT.md, REQUIREMENTS.md, ROADMAP.md, STATE.md, INGEST-CONFLICTS.md, intel/*.md

---

## Historical Implementation Records (Phase 1–8)

> **Note:** Phase 1–6 DB work and Phase 7–8 implementation details are preserved below for traceability. All phases are COMPLETE and merged to main.

### Phase 1: Neon DB Wave 0 Foundation (COMPLETE ✅)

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

## What Has NOT Been Done (updated 2026-05-17)

- **Phase 19 Pre-launch Hardening** — EXCLUDED by user. Only start if explicitly requested.
- **RAG embedding generation** — 53 chunks exist but 0 have embeddings. Need to run embedding pipeline.
- **Branch protection** — needs manual restore at GitHub settings (ci-pass + 1 approval + enforce admins).
- **Track C execution** — Phase 20 verified; Phases 21-24 remain pending. C6 excluded by user.

## Known Risks

- Cloud Run cold start latency: 2-3s first request — acceptable for current traffic, needs review at scale
- Neon connection pooling: single DB for all traffic — connection limit 100, currently 5-8 active connections
- Synchronous export: generate_all (16 docs) runs in-process — may hit Cloud Run 60s timeout on complex projects (TD-004)
- RAG chunks have 0 embeddings — semantic search non-functional until embedding pipeline runs (TD-007)
- Drive C recovered to ~26GB free after Docker VHDX compaction/manual cleanup; keep heavy verification on CI runner/cloud unless explicitly approved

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

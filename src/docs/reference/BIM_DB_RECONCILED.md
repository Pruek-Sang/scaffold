---
title: "SCAFFOLD — Canonical BIM / DB Schema Direction"
created: "2026-05-02"
updated: "2026-05-02-v2"
status: canonical
type: reference
tags: [bim, database, schema, canonical, reconciliation]
importance: core
---

# BIM / DB Schema Direction — Reconciled Canonical

> **Authoritative direction for all BIM/DB work.**
> Reconciles `BIM_DB_DESIGN.md` (lightweight, 8-table) with `SCAFFOLD_database_raw_summary.txt` (43-table, detailed).
> Start here. Read supporting ADRs for specific decisions.

---

## Core Identity

```
SCAFFOLD DB = Room-first + Discipline-separated + Design-run versioned
            + Traceable result/BOQ/drawing + Append-only audit/legal
```

### NOT

- Chat history + JSON blob as source of truth
- Single `project_items` table for everything
- Catalog used as runtime data
- Results overwritten in place
- Prices overwritten silently
- Exports without spec/run provenance

---

## Table Groups (Reconciled)

### A. Auth / Security (`admin` schema)

| Table | Notes |
|-------|-------|
| `users` | Core user table; auth via FastAPI/JWT |
| `auth_sessions` | Refresh token management, revokable |
| `roles` + `user_roles` | Role-based access |
| `security_events` | Login failures, suspicious activity |
| `user_consents` | Disclaimer/ToS acceptance |

_Not in BIM_DB_DESIGN's 8-table scope — added per raw_summary requirement._

### B. Project / Conversation (`bim` schema)

| Table | Notes |
|-------|-------|
| `projects` | Root entity — linked to all project data |
| `project_members` | Multi-user project access |
| `conversations` | Separable chat sessions within a project |
| `messages` | Chat history — NOT source of truth |
| `message_attachments` | File references in messages |

_Conversation tables enable multi-chat UX without polluting the spec/run tables._

### C. BIM Core (`bim` schema)

| Table | Notes |
|-------|-------|
| `floors` | Floor hierarchy within project |
| `rooms` | **Primary BIM unit** — all disciplines trace to rooms |
| `room_elements` | Architectural elements (walls, doors, windows) |
| `project_specs` | **Versioned** single source of truth (see ADR-002) |
| `assumptions` | Per-field assumption metadata (confidence, source) |
| `missing_inputs` | Tracked missing fields per spec version |

_Room-first architecture: every discipline runtime row traces back to `rooms`._

### D. Discipline Runtime (`bim` schema)

| Table | Discipline | Notes |
|-------|-----------|-------|
| `electrical_loads` | Electrical | Per-room loads (appliances, lighting, outlets) |
| `electrical_circuits` | Electrical | Grouped circuits from design run |
| `electrical_circuit_loads` | Electrical | Junction: circuit ←→ load |
| `plumbing_fixtures` | Sanitary | Per-room fixtures (WC, lavatory, shower) |
| `plumbing_segments` | Sanitary | Pipe network graph edges from design run |
| `structural_elements` | Civil | Beams, columns, slabs, footings from design run |
| `solar_components` | Solar | Panels, inverters, mounting from design run |

_Separate tables per discipline — no data pollution (see ADR-003)._

### E. Run / Results / Validation (`bim` schema)

| Table | Notes |
|-------|-------|
| `design_runs` | **Immutable** — each run is a new row (see ADR-005) |
| `calc_results` | Polymorphic result storage (see ADR-004) |
| `design_artifacts` | Intermediate artifacts (SLD JSON, pipe graphs) |
| `standard_profiles` | Versioned standard/threshold configs |
| `validation_rules` | Rule definitions per standard profile |
| `validation_results` | Per-rule results for a design run |

_Design runs reference specific `project_specs` version + `standard_profiles` version + `price_books`._

### F. Catalog / Price / BOQ (`bim` schema)

| Table | Notes |
|-------|-------|
| `catalog_entries` | **Polymorphic JSONB** — one table for all component types |
| `price_books` | Versioned price collections (e.g., 2026-Q2) |
| `price_book_items` | Prices per catalog entry per price book |
| `boq_items` | **Price-snapshotted** (see ADR-006) |
| `quantity_traces` | BOQ quantity ← calculation source mapping |

_Catalog is polymorphic (like Mozart pattern). Prices are versioned and snapshotted._

### G. Drawing / Export / Files / RAG (`bim` schema)

| Table | Notes |
|-------|-------|
| `drawing_layers` | Layer definitions per project |
| `drawing_objects` | 2D geometry objects per design run (traceable) |
| `project_files` | File metadata (files stored in R2/S3) |
| `exports` | Exported output records per design run |
| `document_chunks` | RAG document chunks with embeddings |

_Drawing objects and exports are children of design runs — never orphaned._

### H. Audit / Legal (`audit` schema)

| Table | Notes |
|-------|-------|
| `audit_events` | **Append-only** data mutation log (see ADR-008) |
| `liability_events` | **Append-only** legal touchpoints (see ADR-008) |

_Separate schema for strict access control. Never modified after insert._

---

## Migration Waves

### Wave 0: DB Bootstrap

**Goal:** Foundational schemas, auth/admin baseline, audit/legal append-only infrastructure.

**Schemas (created before any tables):**
| Schema | Purpose |
|--------|---------|
| `bim` | All BIM-domain tables |
| `admin` | Auth, sessions, roles, user management |
| `audit` | Append-only audit and liability events |

**Tables created in Wave 0:**
| Table | Schema | Notes |
|-------|--------|-------|
| `users` | `admin` | Core user table; auth via FastAPI/JWT |
| `auth_sessions` | `admin` | Refresh token management, revokable |
| `roles` | `admin` | Role definitions |
| `user_roles` | `admin` | User-to-role assignments |
| `audit_events` | `audit` | Append-only data mutation log |
| `liability_events` | `audit` | Append-only legal touchpoint log |

**Functions (documented here; implemented as database functions during SQL discussion):**
| Function | Schema | Purpose |
|----------|--------|---------|
| `set_updated_at()` | `bim` | Trigger function to auto-set `updated_at` on row update |
| `log_audit_event()` | `audit` | Controlled INSERT into `audit_events` with parameterized fields |
| `record_liability_event()` | `audit` | Controlled INSERT into `liability_events` with parameterized fields |

**Phase B Boundary (Stop Before SQL):**
- This document defines the *design* for Wave 0.
- Actual `CREATE TABLE`, `CREATE FUNCTION`, and Alembic migration code are **deferred to the SQL discussion** (see `PHASE_B_SQL_DISCUSSION_BRIEF.md`).
- No SQL statements, no migration files, no Alembic initialization happen until after explicit discussion with the user.

### Wave 1: Spec Compiler MVP

Goal: Project creation, spec versioning, room schedule, missing inputs.

**Tables:** `projects`, `project_members`, `floors`, `rooms`, `room_elements`, `project_specs`, `assumptions`, `missing_inputs`, `conversations`, `messages`

### Wave 2: Discipline Inputs

Goal: Engineer can populate per-discipline data.

**Tables:** `electrical_loads`, `electrical_circuits`, `electrical_circuit_loads`, `plumbing_fixtures`, `plumbing_segments`, `structural_elements`, `solar_components`

### Wave 3: Run / Results / BOQ

Goal: Full calculation pipeline with traceable results.

**Tables:** `design_runs`, `calc_results`, `design_artifacts`, `standard_profiles`, `validation_rules`, `validation_results`, `boq_items`, `quantity_traces`

### Wave 4: Drawing / Export / Audit / Legal

Goal: Output + governance.

**Tables:** `drawing_layers`, `drawing_objects`, `project_files`, `exports`, `document_chunks`, `audit_events`, `liability_events`

---

## Source-of-Truth Rules

| Entity | Source of Truth | Stored In |
|--------|----------------|-----------|
| Project specification | Versioned `project_specs` | `bim.project_specs` |
| Room definition | `rooms` table | `bim.rooms` |
| Discipline runtime data | Per-discipline tables | `bim.electrical_loads`, `bim.plumbing_fixtures`, etc. |
| Calculation results | `calc_results` (per design run) | `bim.calc_results` |
| BOQ prices | Snapshotted in `boq_items.price_snapshot` | `bim.boq_items` |
| Catalog data | `catalog_entries` (polymorphic) | `bim.catalog_entries` |
| Price book | `price_books` + `price_book_items` | `bim.price_books`, `bim.price_book_items` |
| Validation results | `validation_results` (per design run) | `bim.validation_results` |
| Drawing objects | `drawing_objects` (per design run) | `bim.drawing_objects` |
| Audit trail | `audit_events` (immutable) | `audit.audit_events` |
| Legal evidence | `liability_events` (immutable) | `audit.liability_events` |

## Anti-Patterns (Do Not Do)

| Anti-Pattern | Why | Instead |
|-------------|-----|---------|
| Single `project_items` table with type discriminator | Data pollution, no meaningful constraints, hard trace | Per-discipline runtime tables |
| Chat message as spec source of truth | Unversioned, unverifiable, LLM hallucination risk | `project_specs` versioned rows |
| Formulas in DB (SQL functions) | Untestable, un-version-controlled | Python calculator modules |
| Results overwritten on recalculate | Loss of audit trail, broken exports | Immutable design runs |
| Price overwritten in catalog | Retroactive BOQ changes | Versioned price books + snapshots |
| Binary files in DB (PDF, DXF, images) | Bloated DB, poor backup/performance | R2/S3 storage + metadata in DB |
| LLM as calculation authority | Non-deterministic, no trace | Deterministic code + LLM for translation only |
| Single `public` schema for everything | Name collisions, messy permissions | Schema namespaces (`bim`, `admin`, `audit`) |

---

## Related

- [ADR-001: Primary DB — Neon](../adr/ADR-001-primary-db-neon.md)
- [ADR-002: Project Spec Source of Truth](../adr/ADR-002-project-spec-source-of-truth.md)
- [ADR-003: Discipline-Separated Runtime Tables](../adr/ADR-003-discipline-runtime-tables.md)
- [ADR-004: Polymorphic Result Trace](../adr/ADR-004-polymorphic-result-trace.md)
- [ADR-005: Immutable Design Runs](../adr/ADR-005-immutable-design-runs.md)
- [ADR-006: BOQ Price Snapshots](../adr/ADR-006-boq-price-snapshots.md)
- [ADR-007: Formulas in Code, Profiles in DB](../adr/ADR-007-formulas-in-code-profiles-in-db.md)
- [ADR-008: Append-Only Audit/Liability](../adr/ADR-008-append-only-audit-liability.md)
- [ADR-009: Schema Namespaces](../adr/ADR-009-schema-namespaces.md)
- [ADR-010: UUID Strategy](../adr/ADR-010-uuid-strategy.md)
- [ADR-011: Room as Primary BIM Unit](../adr/ADR-011-room-as-primary-bim-unit.md)
- [ADR-012: Catalog Polymorphism JSONB](../adr/ADR-012-catalog-polymorphism-jsonb.md)
- [BIM_DB_RATIONALE.md](BIM_DB_RATIONALE.md) — Why these decisions were made
- [CONTEXT_INDEX.md](../CONTEXT_INDEX.md) — Agent loading guide
- [PHASE_B_SQL_DISCUSSION_BRIEF.md](PHASE_B_SQL_DISCUSSION_BRIEF.md) — Pre-SQL discussion stop-point brief

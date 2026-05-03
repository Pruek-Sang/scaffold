# Requirements — SCAFFOLD Thai Residential BIM Platform

> Derived from source-of-truth docs (v2 Handoff + BIM_DB_RECONCILED + ADRs).
> Formal UAT criteria — each requirement is falsifiable.

---

## R-GROUP-1: DB Foundation

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-001 | Neon PostgreSQL as primary DB with asyncpg driver | CRITICAL | ADR-001 |
| R-002 | Three schema namespaces: `bim`, `admin`, `audit` | CRITICAL | ADR-009 |
| R-003 | Every table uses UUID PK with `gen_random_uuid()` | CRITICAL | ADR-010 |
| R-004 | All timestamp columns use `TIMESTAMPTZ` (not `TIMESTAMP`) | CRITICAL | ADR-010 |
| R-005 | Alembic migration management in `src/database/migrations/` | CRITICAL | ADR-001 |
| R-006 | Seed scripts in `src/database/seeds/` (idempotent) | HIGH | DB Handoff 5.16 |
| R-007 | `pgcrypto` extension enabled for `gen_random_uuid()` | HIGH | Phase B Brief Issue 10 |
| R-008 | DB connection via `.env`, not hardcoded | CRITICAL | ADR-001 |
| R-009 | Wave 0 creates schemas before tables (separate preparatory step) | HIGH | Phase B Brief |

## R-GROUP-2: Price / Reference Seed Strategy

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-010 | Central/reference prices seedable only via versioned `price_books` / `price_book_items` | HIGH | ADR-006 |
| R-011 | Every price book has source metadata (supplier, effective date range, confidence/status) | HIGH | DB Handoff |
| R-012 | `price_book_items` records unit price, currency, source, effective_start/end dates | HIGH | ADR-006 |
| R-013 | BOQ snapshots freeze unit price at design run time via `boq_items.price_snapshot` | CRITICAL | ADR-006 |
| R-014 | Price seed verification is a separate step — price seeds NOT legal-authoritative until verified and source-tracked | HIGH | Inferred from ADR-006 + liability patterns |
| R-015 | Seed scripts must be idempotent (INSERT ... ON CONFLICT DO NOTHING) | HIGH | DB Handoff 5.16 |
| R-016 | Catalog seed data (~250 rows across 25+ kinds) sourced from BIM_DB_DESIGN.md + v2 Appendix B | HIGH | Appendix B |

## R-GROUP-3: BIM Core

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-017 | Room as primary BIM unit — all discipline rows trace to `bim.rooms.id` | CRITICAL | ADR-011 |
| R-018 | `bim.project_specs` is versioned source of truth (never chat messages) | CRITICAL | ADR-002 |
| R-019 | Property status/provenance stored in `bim.assumptions` table (NOT in-row) | HIGH | v2 B.2 |
| R-020 | `bim.assumptions` has fields: source_table, source_row_id, field_name, value_json, status, source, confidence, modified_by, modified_at | HIGH | DB Handoff 5.5 |
| R-021 | `bim.rooms` has `project_id`, `floor_id`, `name`, `room_type`, `area_sqm`, `status` | HIGH | BIM_DB_RECONCILED |
| R-022 | `bim.room_elements` has `room_id`, `element_type`, `type_code`, `status`, `props_json` | HIGH | BIM_DB_RECONCILED |
| R-023 | LOD progression 100–500 with column on `project_specs` + per-room override | MEDIUM | v2 Handoff |

## R-GROUP-4: Catalog / Type Catalog

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-024 | Single `bim.catalog_entries` table with `kind` + `data` JSONB | CRITICAL | ADR-012 |
| R-025 | Shared columns: `code` (UNIQUE), `name`, `description`, `manufacturer`, `model`, `unit` | HIGH | ADR-012 |
| R-026 | JSONB reserved for catalog/reference data ONLY — runtime data stays fully relational | CRITICAL | ADR-012 |
| R-027 | Application-layer validation per `kind` (Python class) | HIGH | ADR-012 |
| R-028 | Index on `(kind, code)` for fast lookup | HIGH | ADR-012 |

## R-GROUP-5: BOQ Snapshotting

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-029 | `boq_items.unit_price_thb` is scalar price snapshotted at run time (authoritative) | CRITICAL | ADR-006 |
| R-030 | `boq_items.price_snapshot` JSONB contains full frozen record: catalog_code, price_book, version, source, locked_at | HIGH | ADR-006 |
| R-031 | FK to `price_book_items` preserved for analytical queries (NOT authoritative) | MEDIUM | ADR-006 |
| R-032 | `boq_items` has `discipline`, `section`, `description`, `quantity`, `unit`, `total_price_thb` | HIGH | ADR-006 |
| R-033 | `quantity_traces` breaks BOQ quantity per source room/formula | MEDIUM | BIM_DB_RATIONALE §5 |

## R-GROUP-6: Audit / Legal

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-034 | `audit.audit_events` — INSERT-only, no UPDATE/DELETE/TRUNCATE | CRITICAL | ADR-008 |
| R-035 | `audit.liability_events` — INSERT-only legal touchpoints | CRITICAL | ADR-008 |
| R-036 | Service-layer audit logging (preferred over DB triggers) | HIGH | ADR-008 |
| R-037 | Audit captures: actor_user_id, event_type, entity_type, entity_id, before/after JSON, ip_address, user_agent, created_at | HIGH | ADR-008 |
| R-038 | All document exports have PRELIMINARY watermark + QR trace | HIGH | v2 Appendix E.5 |
| R-039 | Engineer sign-off recorded in `audit.liability_events` with disclaimer_version, content_snapshot | HIGH | Appendix v2.1 N.2 |

## R-GROUP-7: Validation / Results

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-040 | `bim.design_runs` immutable — status transitions: queued→running→completed/failed | CRITICAL | ADR-005 |
| R-041 | `bim.calc_results` with polymorphic `source_table` + `source_id` | HIGH | ADR-004 |
| R-042 | `bim.validation_rules` — rule definitions per standard profile | HIGH | BIM_DB_RECONCILED |
| R-043 | `bim.validation_results` — per-rule results for a design run | HIGH | BIM_DB_RECONCILED |
| R-044 | Validation engine is deterministic code (NOT LLM-based) | CRITICAL | v2 Handoff C.3 |
| R-045 | `bim.standard_profiles` — versioned standard/threshold configs | MEDIUM | BIM_DB_RECONCILED |

## R-GROUP-8: UI / Workspace

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-046 | Object-Oriented UX (not form-based) | CRITICAL | v2 Handoff |
| R-047 | 4 main views: Brief (Chat), Canvas (2D/3D), Schedule (Table), Engineer Review | HIGH | v2 Handoff |
| R-048 | 3-tier audience: Owner / Engineer / Contractor with RBAC | HIGH | v2 Handoff |
| R-049 | Type Catalog as archetype selector (1 click → 20+ properties) | HIGH | v2 Handoff |
| R-050 | Property Status Pattern: confirmed / default / unknown / engineer_only / calculated | HIGH | v2 Appendix A.2 |

## R-GROUP-9: AI Governance

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-051 | 4-tier AI: NLP Extractor / Co-Pilot / RAG / Governance Layer | HIGH | v2 Handoff Part C |
| R-052 | Governance Layer is rule-based (no LLM) — pre-validates every expensive operation | HIGH | v2 Handoff Part F |
| R-053 | Token quotas enforced per user, per project, per role | HIGH | v2 Handoff Part F |
| R-054 | AI NEVER decides pass/fail on code compliance | CRITICAL | v2 Handoff C.3 |
| R-055 | AI NEVER outputs final structural/engineering numbers | CRITICAL | v2 Handoff C.3 |
| R-056 | Tier 2 (Co-Pilot) must cite Tier 3 (RAG) sources | HIGH | v2 Handoff C.3 |
| R-057 | RAG is read-only: separate `agent_reader` DB role, whitelisted queries only | HIGH | Appendix v2 C.3 |

## R-GROUP-10: Operational

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| R-058 | RBAC tables: `admin.roles`, `admin.user_roles` seeded with owner/engineer/contractor | HIGH | BIM_DB_RECONCILED |
| R-059 | Auth via custom JWT RS256 + `admin.auth_sessions` | HIGH | ADR-001 |
| R-060 | Engineer license verification with `admin.engineer_licenses` table | MEDIUM | Appendix v2.1 I.3 |
| R-061 | Engineer 2FA (TOTP) | MEDIUM | Appendix v2.1 I.7 |
| R-062 | PDPA compliance: `admin.user_consents`, privacy policy, data portability | MEDIUM | Appendix v2.1 N.1 |
| R-063 | i18n architecture framed from Wave 1 (Thai-first, ASEAN-ready) | MEDIUM | Appendix v2.1 L.1 |
| R-064 | Error codes in format `E[Layer][Category][Number]` with Thai + English messages | LOW | Appendix v2.1 K.1 |
| R-065 | Observability: structured logging, health endpoints, AI cost dashboard | LOW | Appendix v2.1 M.1 |

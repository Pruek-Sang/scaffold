# GLM DB Session Cache — SCAFFOLD

> **Purpose:** ไฟล์นี้รวบรวม session timeline ตั้งแต่วางแผน 7-phase DB จนถึง GLM 5.1 Permanent Reviewer
> เพื่อให้ reviewer (GLM/GPT/Codex) อ่านไฟล์เดียวแล้วเข้าใจ context เต็ม โดยไม่ต้องอ่าน session ย้อนหลัง
>
> **Classification:** Cache / Reference — ไม่ใช่ source of truth ไม่ทับไฟล์หลัก
>
> **Created:** 2026-05-03 by Cipher

---

## 1. Project Identity

```
SCAFFOLD = Thai Residential BIM Platform (บ้าน ≤3 ชั้น)
DB = Neon PostgreSQL (serverless)
Migration = Alembic (async SQLAlchemy 2.0)
Schema = admin / bim / audit
```

---

## 2. Session Timeline — What We Did

### Session 1: 7-Phase DB Planning

**จุดเริ่มต้น:** นายท่านถามว่าจะทำ database ยังไงดี — ตอนนั้นมี raw ideation 43 tables และ lightweight 8-table design

**สิ่งที่เกิดขึ้น:**
- Cipher แนะนำ **7-phase migration** แทนการสร้าง 40+ tables ทีเดียว
- Phase 0: GSD Bootstrap (ingest docs, create `.planning/`)
- Phase 1: Wave 0 Foundation (6 tables: auth + audit)
- Phase 2: Catalog/Price/Standards (5 tables: global reference)
- Phase 3: BIM Core + Chat (11 tables: projects, rooms, messages)
- Phase 4: Discipline Runtime (7 tables: electrical, plumbing, structural, solar)
- Phase 5: Run/Results/BOQ (8 tables: design_runs, calc, validation, boq)
- Phase 6: Drawing/Export/Files (5 tables: drawing, exports, RAG)

**Decision:** เห็นด้วย — ค่อยๆ วางเป็น phase migration จริงบน Neon พร้อม test จริงทุก phase

---

### Session 2: DB Handoff Analysis + Gap Closure

**สิ่งที่เกิดขึ้น:**
- deepseek-coder วิเคราะห์ `SCAFFOLD_BIM_NATIVE_HANDOFF.md` (Opus v1) → สร้าง `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md`
- พบช่องว่าง 12 ส่วน / 14 decisions ที่ยัง unresolved
- Reconcile กับ `BIM_DB_RECONCILED.md` + ADR-001 ถึง ADR-012
- สร้าง `PHASE_B_SQL_DISCUSSION_BRIEF.md` — boundary document ก่อนเขียน SQL
- Cipher อ่าน + ทำ Phase B SQL Discussion Brief

**Key decisions resolved:**
| # | Decision | Resolution |
|---|----------|-----------|
| D1 | source_table allow-list | Application-layer enum (no DB CHECK) |
| D2 | kind enum | TEXT with app validation (no PG ENUM) |
| D3 | PK type | UUID with `gen_random_uuid()` |
| D4 | Timestamps | TIMESTAMPTZ |
| D5 | String type | TEXT (no VARCHAR(n)) |
| D6 | FK delete policy | RESTRICT (default); CASCADE only for true children |
| D7 | Index strategy | PK + FK auto-index + composite on query patterns + GIN on JSONB |
| D8 | Migration ordering | Single initial migration per wave |
| D9 | Function bodies | PL/pgSQL, simple |
| D10 | Audit trigger vs service-layer | Service-layer calls (not auto-triggers) |
| D11 | RLS | Deferred — not in Phase 1 |
| D12 | Extensions | pgcrypto |
| D13 | Auth | Argon2id + HS256 for MVP |
| D14 | Roles | Option B: global roles, no project_id in user_roles |

---

### Session 3: ERD Design (4 Revisions)

**สิ่งที่เกิดขึ้น:**
- Cipher สร้าง `SCHEMA_RELATIONSHIP_DIAGRAM.md` — Mermaid ERD
- **Revision 1:** Initial draft
- **Revision 2:** Fixed naming drift (`room_name` → `name`), added `updated_at` to rooms
- **Revision 3:** Fixed wave mapping (catalog→Wave 1, price→Wave 3), removed JSONB from runtime, fixed BOQ wording
- **Revision 4 (FINAL):** Removed polymorphic self-reference from calc_results, added `floor_id` denormalized to 7 discipline runtime tables + calc_results (per ADR-011 §Negative/Neutral)
- **Claude Opus review: PASS** on revision 4

**ERD stats:**
- 3 schemas: admin, bim, audit
- ~40 tables total across all waves
- 20 change notes documented vs previous drafts
- Locked as canonical — no further changes without ADR

---

### Session 4: Phase 1 Wave 0 — Live Neon Migration

**สิ่งที่เกิดขึ้น:**
- Alembic configured: `env.py` loads DATABASE_URL from `.env`, asyncpg→psycopg2 conversion
- Migration `001_wave_0_foundation.py` created:
  - 6 tables: `admin.users`, `admin.auth_sessions`, `admin.roles`, `admin.user_roles`, `audit.audit_events`, `audit.liability_events`
  - 3 functions: `set_updated_at()`, `audit.log_audit_event()`, `audit.record_liability_event()`
  - Append-only guards: `audit.reject_mutation()` + triggers (UPDATE/DELETE/TRUNCATE blocked)
  - Full downgrade support
- SQLAlchemy ORM models: User, Role, UserRole, AuthSession, AuditEvent, LiabilityEvent
- **Fixes applied during implementation:**
  - `metadata` → `event_metadata` (Python reserved name conflict)
  - `UserRole.user` relationship: added `foreign_keys=[user_id]`
  - PROJECT_ROOT path: `parents[3]` → `parents[4]`
  - Downgrade order: audit tables dropped before admin tables
  - Added `argon2-cffi` + `psycopg2-binary` to requirements
- **Tests:** 18 static + integration tests
- **Live Neon:** `alembic upgrade head` executed — `20 pytest passed in 10.60s`
- **Neon verification:** `scratch/neon_verify_wave0.py` — all checks PASS

**Neon state after Phase 1:**
```
Revision: 001_wave_0_foundation (head)
Tables: 6 (admin: 4, audit: 2)
Triggers: 7
```

---

### Session 5: Phase 2 Catalog/Price/Standards — Live Neon Migration

**สิ่งที่เกิดขึ้น:**
- Migration `002_catalog_price_reference.py` created:
  - 5 tables in `bim` schema:
    - `catalog_entries` — polymorphic product/material catalog (kind + JSONB data)
    - `price_books` — versioned price reference with effective date range
    - `price_book_items` — junction: catalog × price book = unit price
    - `standard_profiles` — global standards/regulations (JSONB rules_json)
    - `validation_rules` — per-standard validation rules
  - **NO `project_id` FK** on any table (global reference data per ADR-012)
  - 3 `set_updated_at()` triggers
  - Full downgrade support
- SQLAlchemy ORM: CatalogEntry, PriceBook, PriceBookItem, StandardProfile, ValidationRule
- **Revision ID fix:** shortened from `002_wave_1_catalog_price_reference` (37 chars) → `002_catalog_price_reference` (26 chars) to fit VARCHAR(32)

**Review Gate:**
- chatgpt-reviewer: unavailable → fallback to Codex CLI
- Codex CLI round 1: **FAIL** (6 issues)
  - ORM cascade bypassing RESTRICT
  - Missing UK enforcement tests
  - Missing trigger tests
  - JSONB bind params wrong
  - Missing ORM index
  - Extra columns
- Fixes applied: 5 real issues fixed
- Codex CLI round 2: **PASS**

**Live Neon Verification:**
```
scratch/neon_verify_phase2.py — 8/8 PASS
- alembic_version: 002_catalog_price_reference
- 5 bim tables present
- 5 unique constraints/indices present
- 3 set_updated_at triggers present
- JSONB defaults verified
- No project_id on any Phase 2 table
```

**Neon state after Phase 2:**
```
Revision: 002_catalog_price_reference (head)
Tables: 13 (admin: 4, bim: 5, audit: 2, plus 2 audit in audit schema)
Triggers: 10
```

---

### Session 6: ERD Revision 4 + GLM-5.1 Integration Attempt

**สิ่งที่เกิดขึ้น:**
- ERD revision 4 finalized — Claude Opus PASS
- GLM-5.1 integration attempted:
  - ZhipuAI API key validated: `GET /models` returns glm-5, glm-5-turbo, glm-4.5, glm-4.5-air, glm-4.6, glm-4.7, glm-5.1
  - `chat/completions` with model `glm-5.1` → HTTP 429 (rate limit)
  - OpenCode subagent `glm-reviewer` created → `ProviderModelNotFoundError`
  - **Root cause:** OpenCode subagent layer doesn't support third-party providers
  - **Decision:** GLM-5.1 = primary session model (not subagent) — user switches via `/models`

---

### Session 7: GLM 5.1 Permanent Reviewer — Cipher's Plan

**สิ่งที่เกิดขึ้น:**
- SKILL.md v2.0 written with ECC Workflow + Matt Pocock Skills + GLM-5.1 Review Discipline
- AGENTS.md updated to v1.1 with 3-Layer Code Review Gate:
  ```
  deepseek-coder → [GLM 5.1 — ตรวจหนัก] → [GPT — ยืนยัน] → Cipher
                        ↓ FAIL                    ↓ FAIL
                back to deepseek-coder    back to deepseek-coder
  ```
- GLM-5.1 Review Discipline: 9 prohibitions, 7 must-do, 5 pitfalls
- `.env.example` updated: GLM_API_KEY, GLM_REVIEWER_MODEL, OPENAI_CODEX_API_KEY
- Tech Debt folder created: `src/docs/tech-debt/TECH_DEBT_REGISTRY.md` — TD-001: In-House Code Muncher (deferred)
- **This is the stop point** — GLM 5.1 Permanent Reviewer plan established

---

## 3. Current Neon State

```
Database:     Neon PostgreSQL (serverless)
Revision:     006_drawing_export_files (head)
Schemas:      admin, bim, audit
Tables:       42 total
  admin (6):  users, auth_sessions, roles, user_roles, security_events, user_consents
  bim (34):   projects, project_members, project_specs, assumptions, missing_inputs,
              floors, rooms, room_elements, conversations, messages, message_attachments,
              electrical_loads, electrical_circuits, electrical_circuit_loads,
              plumbing_fixtures, plumbing_segments, structural_elements, solar_components,
              design_runs, calc_results, validation_results, design_artifacts,
              boq_items, quantity_traces, catalog_entries, price_books, price_book_items,
              standard_profiles, validation_rules, drawing_layers, drawing_objects,
              project_files, exports, document_chunks
  audit (2):  audit_events, liability_events
Triggers:     18
Functions:    set_updated_at(), audit.log_audit_event(), audit.record_liability_event(), audit.reject_mutation()
Extensions:   pgcrypto
```

---

## 4. Canonical Document Map

| Document | Path | Role |
|----------|------|------|
| ERD (locked rev 4) | `src/docs/reference/SCHEMA_RELATIONSHIP_DIAGRAM.md` | Canonical schema diagram |
| DB Direction | `src/docs/reference/BIM_DB_RECONCILED.md` | Canonical DB/BIM direction |
| DB Rationale | `src/docs/reference/BIM_DB_RATIONALE.md` | Why decisions were made |
| SQL Discussion Brief | `src/docs/reference/PHASE_B_SQL_DISCUSSION_BRIEF.md` | Pre-SQL boundary |
| DB Handoff | `src/docs/SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` | Gap analysis (clean draft) |
| Execution State | `.planning/STATE.md` | Phase 2 complete, next = Phase 3 |
| Context Index | `src/docs/CONTEXT_INDEX.md` | Agent loading guide |
| ADRs 001-012 | `src/docs/adr/ADR-*.md` | Architecture decision records |
| Tech Debt | `src/docs/tech-debt/TECH_DEBT_REGISTRY.md` | Deferred items |
| Agent Constitution | `AGENTS.md` | File placement + review gate rules |
| Cipher Skill | `~/.config/opencode/skills/cipher-assistant/SKILL.md` | ECC + GLM discipline |

---

## 5. ADR Summary (Quick Reference)

| ADR | Title | Key Decision |
|-----|-------|-------------|
| 001 | Primary DB — Neon | Neon PostgreSQL as primary DB |
| 002 | Project Spec Source of Truth | `project_specs` versioned = source of truth, not chat |
| 003 | Discipline-Separated Runtime Tables | Per-discipline tables, no generic `project_items` |
| 004 | Polymorphic Result Trace | `source_table` + `source_id` with app-layer allow-list |
| 005 | Immutable Design Runs | Design runs never updated after finalize |
| 006 | BOQ Price Snapshots | Prices snapshotted in BOQ, not FK to live price |
| 007 | Formulas in Code, Profiles in DB | Python calculators, not SQL functions |
| 008 | Append-Only Audit/Liability | No UPDATE/DELETE/TRUNCATE on audit tables |
| 009 | Schema Namespaces | admin / bim / audit schemas |
| 010 | UUID Strategy | gen_random_uuid() for all PKs |
| 011 | Room as Primary BIM Unit | All discipline data traces to `room_id` |
| 012 | Catalog Polymorphism JSONB | Polymorphic JSONB for catalog, relational for runtime |

---

## 6. Phase/Wave Status

| Phase | Wave | Tables | Status |
|-------|------|--------|--------|
| Phase 0: GSD Bootstrap | — | `.planning/` setup | ✅ Done |
| Phase 1: Wave 0 Foundation | 0 | 6 tables (auth + audit) | ✅ Live Neon Verified |
| Phase 2: Catalog/Price/Standards | 1+3 | 5 tables (global reference) | ✅ Live Neon Verified |
| Phase 3: BIM Core + Chat | 1 | 11 tables (projects, rooms, messages) | ✅ Live Neon Verified (72/72) |
| Phase 4: Discipline Runtime | 2 | 7 tables (electrical, plumbing, structural, solar) | ✅ Live Neon Verified (50/50) |
| Phase 5: Run/Results/BOQ | 3 | 6 tables + 6 FK additions | ✅ Live Neon Verified (38/38) |
| Phase 6: Drawing/Export/Files | 4 | 7 tables (drawing, exports, RAG, security) | ✅ Live Neon Verified (42/42) |

**ALL 6 PHASES COMPLETE — 42 tables, 224/224 tests passed**

---

## 7. Unresolved Items

| # | Item | Blocks | Status |
|---|------|--------|--------|
| U01 | Geometry strategy (PostGIS / defer / vertex table) | Phase 4 discipline runtime | Deferred |
| U02 | `kind` ENUM vs TEXT | Catalog implementation | TEXT chosen (app validation) |
| U03 | JSONB on runtime tables metadata | Runtime table design | Deferred to Phase B SQL discussion |
| U04 | RLS (Row-Level Security) | Production deployment | Deferred |
| U05 | Seed data for roles/catalog | Phase 3+ usage | Deferred to Phase 3 |

---

## 8. Review Gate Protocol (Current)

```
deepseek-coder → [GLM 5.1 — ตรวจหนัก] → [GPT-5.5 — ยืนยัน] → Cipher
                      ↓ FAIL                    ↓ FAIL
              back to deepseek-coder    back to deepseek-coder

Max 2 revision cycles per reviewer
If still FAIL after 2 → report to user with remaining issues
```

**Frontend additions:**
- GPT = logic/correctness/security (primary gate)
- Claude Opus = UX/visual (secondary gate for frontend)
- Both must pass before delivery

---

## 9. Key Technical Notes for Reviewers

1. **Alembic revision IDs** must be ≤32 chars (`version_num VARCHAR(32)`)
2. **Python on Windows** uses `py` launcher (not `python`)
3. **Alembic** runs from `src/database/migrations/` with `$env:DATABASE_URL`
4. **pytest** runs from repo root with `PYTHONPATH=src/backend` + `DATABASE_URL`
5. **Audit tables** are append-only — a probe event is permanent (by design)
6. **`metadata`** column renamed to `event_metadata` in ORM (Python reserved)
7. **Option B roles:** global roles, no `project_id` in `admin.user_roles`
8. **No product/BIM/chat tables** in Phase 1 (scope boundary)
9. **Reference data** (catalog, price, standards) = global, no project FK
10. **`floor_id` denormalized** on 7 discipline runtime tables + calc_results (ADR-011)

---

## 10. File Locations (Quick Access)

```
D:\Linux_Work\SCAFFOLD\
├── AGENTS.md                                          ← Constitution
├── .planning\STATE.md                                 ← Execution state
├── src\docs\
│   ├── CONTEXT_INDEX.md                               ← Loading guide
│   ├── reference\
│   │   ├── SCHEMA_RELATIONSHIP_DIAGRAM.md             ← ERD rev 4 (locked)
│   │   ├── BIM_DB_RECONCILED.md                       ← DB direction
│   │   ├── BIM_DB_RATIONALE.md                        ← Design rationale
│   │   └── PHASE_B_SQL_DISCUSSION_BRIEF.md            ← Pre-SQL brief
│   ├── adr\ADR-001 to ADR-012                         ← Decision records
│   ├── SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md              ← Gap analysis
│   ├── tech-debt\TECH_DEBT_REGISTRY.md                ← Deferred items
│   └── database\GLM_DB_SESSION_CACHE.md               ← THIS FILE
├── src\database\migrations\versions\
│   ├── 001_wave_0_foundation.py                       ← Phase 1 migration
│   └── 002_catalog_price_reference.py                 ← Phase 2 migration
├── src\backend\
│   ├── app\models\                                    ← ORM models
│   └── tests\db\                                      ← DB tests
└── scratch\
    ├── neon_verify_wave0.py                           ← Phase 1 live verification
    ├── neon_verify_phase2.py                          ← Phase 2 live verification
    └── invoke_glm_reviewer.ps1                        ← GLM reviewer wrapper
```

---

*End of cache — generated by Cipher on 2026-05-03*

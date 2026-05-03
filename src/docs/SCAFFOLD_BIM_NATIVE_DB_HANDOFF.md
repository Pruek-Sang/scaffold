# 🏗️ SCAFFOLD BIM-Native — Database Handoff Document

> **เอกสารส่งต่อ (Handoff Document) สำหรับ AI/Developer ตัวต่อไป**
> สรุปการวิเคราะห์ DB content ใน `SCAFFOLD_BIM_NATIVE_HANDOFF.md` + ช่องว่างที่ต้องปิดก่อน implement Database + Full Test Plan
> ผู้เขียน: deepseek-coder (พิจารณาตามคำสั่งนายท่าน)

---

## 📋 Document Metadata

| Field | Value |
|---|---|
| **Document Type** | AI-to-AI Handoff — DB Analysis + Gap Closure |
| **Project** | SCAFFOLD — Thai Residential BIM Platform |
| **Author (AI)** | deepseek-coder (ตามคำสั่ง Cipher) |
| **Date** | 2026-05-02 |
| **Conversation Range** | "SCAFFOLD BIM-Native Handoff" → "DB Implementation Gate" |
| **Purpose** | วิเคราะห์ DB content ใน SCAFFOLD_BIM_NATIVE_HANDOFF.md, ชี้ช่องว่าง, เสนอ DB design direction, กำหนด test strategy ก่อนเริ่ม implement |
| **Predecessor** | `SCAFFOLD_BIM_NATIVE_HANDOFF.md` (Omnia/Claude Opus 4.7), `BIM_DB_RECONCILED.md`, ADR-001 ถึง ADR-012 |
| **Target Audience** | Cipher (orchestrator), DeepSeek (implementer), Claude Opus (review), next AI handoff cycle |
| **Owner** | "นายท่าน" (Project Owner) |

---

> ⚠️ **STATUS: CLEAN DRAFT — FORMAL REVIEW BYPASSED**
> 
> ไฟล์นี้ผ่านการ cleanup ครบทุกจุดแล้ว (ไม่มี placeholder, ไม่มี executable SQL/Alembic/test snippets, geometry JSONB blocked-by-default, tone เป็นกลาง) แต่ **ยังไม่ผ่าน formal review gate** เนื่องจาก reviewer ไม่ว่างในรอบนี้
> 
> **สิ่งที่ยังไม่ผ่านการ validate / ยังเป็น unresolved:**
> - ไอเดียจาก `SCAFFOLD_BIM_NATIVE_HANDOFF.md` (Opus) ยังไม่ได้ validate กับข้อจำกัดการ implement จริง
> - DB decision matrix มี 14 decisions บางส่วนยังเป็น `UNRESOLVED — must be answered before Wave 0 migration`
> - Geometry spatial strategy (PostGIS / defer / vertex table) ยัง unresolved ต้องรอ decision จากนายท่าน
> - Design direction ในเอกสารนี้ align กับ ADR-001 → ADR-012 แต่ยังไม่เคย run จริงผ่าน Alembic migration หรือ test
> - Catalog JSONB schema shapes, FK policies, index strategy, RLS design — ทั้งหมด deferred ไป SQL discussion
> 
> ใช้อ่านประกอบการตัดสินใจ SQL ได้ แต่ **ห้ามถือเป็น final approved design** ก่อน review gate ผ่าน

---

## 🎯 Executive Summary

`SCAFFOLD_BIM_NATIVE_HANDOFF.md` โดย Omnia (Claude Opus 4.7) เป็นเอกสาร handoff ระดับสูงที่เน้น:

- **UX/Architecture Vision** — BIM-Native principles, Object-Oriented UX, Type Catalog, Document-as-View
- **Conceptual Data Model** — TypeScript interfaces: Project → SpecVersion → Building → Floor → Space → Element
- **Property Status Pattern** — confirmed/default/unknown/engineer_only/calculated with provenance
- **Three key patterns**: Property\<T\>, TypeCatalog, Persistent GUID
- **Critical rule**: ห้ามใช้ JSON blob เก็บข้อมูล BIM Core

**สิ่งที่เอกสารนี้มีและไม่มีเกี่ยวกับ Database:**

| Dimension | Status | Detail |
|-----------|--------|--------|
| BIM conceptual hierarchy | ✅ Rich | Project → SpecVersion → Building → Floor → Space → Element |
| Property status | ✅ Strong conceptual | Property\<T\> with source+confidence+timestamp |
| Type catalog pattern | ✅ Good | Code-driven example with Thai data |
| Versioning concept | ✅ Present | SpecVersion array in Project interface |
| Audit concept | ✅ Mentioned | `audit_log: AuditEvent[]` on Project |
| Persistent GUID | ✅ Stated | Rule 3: Every object needs immutable UUID |
| Concrete SQL schema | ❌ Missing | No CREATE TABLE, no column types, no constraints |
| Relationship mapping | ❌ Missing | FK directions, ON DELETE policy undefined |
| Geometry representation | ❌ Missing | Polygon type conceptual but no SQL mapping |
| Discipline runtime tables | ❌ Missing | Only conceptual Fixture[]/ElectricalLayout embedded in Space |
| Catalog vs Runtime boundary | ❌ Ambiguous | TypeCatalog interface mixed reference + runtime concerns |
| Validation results | ❌ Missing | ValidationEngine returns report but no persistence |
| BOQ/document traceability | ❌ Missing | Document is "view of model" but storage/versioning unspecified |
| Auth/RBAC persistence | ❌ Missing | Permission matrix in code, no user/session/role tables |
| Migration strategy | ❌ Missing | No Alembic plan, no wave ordering |
| Test strategy | ❌ Missing | No DB test plan at all |
| Index/performance | ❌ Missing | No mention of query patterns or indexes |
| RLS/security | ❌ Missing | No mention of row-level security |

**สรุป:** เอกสาร Omnia เป็น architecture vision ที่มีรายละเอียดสูง แต่ยังไม่ได้ลงลึกถึงระดับที่พร้อมนำไป implement Database โดยตรง ต้องมีการ reconcile กับ `BIM_DB_RECONCILED.md` + ADR-001–012 และกำหนด test strategy ก่อนเขียน SQL/Alembic

---

## 📜 Part 1: Cipher's Assessment — After Reading SCAFFOLD_BIM_NATIVE_HANDOFF.md

### 1.1 จุดแข็งของเอกสาร (Database-relevant)

| # | Strength | Why It Matters for DB |
|---|----------|----------------------|
| S1 | **Conceptual hierarchy clear** | Project → SpecVersion → Building → Floor → Space → Element map directly to tables: `projects`, `project_specs`, `floors`, `rooms`, `room_elements` |
| S2 | **Property\<T\> pattern is implementable** | Can be stored as JSONB metadata per row or in a separate `properties` table — the concept is DB-ready |
| S3 | **Type Catalog has concrete Thai data** | Seed-ready — walls (W1, W2), doors, windows with real THB prices and material layers |
| S4 | **LOD progression defined** | SpecVersion.lod_level (100–500) maps to `project_specs.lod_level` column |
| S5 | **Audit concept exists** | Append-only log with event_type, actor, before/after — matches ADR-008 |
| S6 | **RBAC matrix defined (3 roles)** | Owner/Engineer/Contractor maps to `admin.roles` + `admin.user_roles` |
| S7 | **Document generator has traceback QR** | Implies `design_run_id` + `model_version` tracking — supports EXECUTION_SEQUENCE_CONVERGED.md Phase I |
| S8 | **"No JSON blob for BIM" rule** | Strong opinion that aligns with discipline-separated tables (ADR-003) |
| S9 | **47 defaults listed with values** | Seed-ready for `assumptions` table with status=DEFAULT |
| S10 | **Brief Mode / Engineer Mode split** | Maps directly to property status: CONFIRMED (brief) vs ENGINEER_ONLY (engineer) |

### 1.2 จุดอ่อน / ช่องว่างที่ต้องเติม (Database-relevant)

| # | Weakness | Impact on DB |
|---|----------|-------------|
| W1 | **Conceptual types mix interface concerns** | `Space` has both architectural (boundary, elements) and MEP (fixtures, electrical) embedded — need separate discipline runtime tables |
| W2 | **Geometry is TypeScript Polygon** | No mapping to PostGIS geometry, no SRID, no GEOMETRY column type |
| W3 | **Versioning is array-based** | `spec_versions: SpecVersion[]` — should be `project_specs` relational table, not an array |
| W4 | **Audit log embedded in Project** | `audit_log: AuditEvent[]` should be separate `audit.audit_events` table, not embedded JSON |
| W5 | **No catalog vs runtime boundary** | `TypeCatalog` interface mixes reference data (catalog) with runtime type instances — need separation per ADR-012 |
| W6 | **No space-less element handling** | Corridor walls, roof beams, site utilities have no room — `room_id` nullable pattern undefined |
| W7 | **No cross-discipline relationships defined** | How does ElectricalLayout in Space relate to `electrical_loads` table? FK chain unclear |
| W8 | **Validation results not persisted** | ValidationReport is returned in code but no mention of `validation_results` table |
| W9 | **No concurrency/stale-read handling** | Multiple users editing same project — optimistic locking? version check? |
| W10 | **No mention of price books** | Catalog has prices embedded (`cost_per_sqm`) — violates ADR-006's price snapshot pattern |
| W11 | **No mention of seed/reference data strategy** | Catalog data assumed in code, not in DB seed scripts |
| W12 | **No environment/deploy/CI for DB** | How to run migrations in dev/staging/prod? No mention |

### 1.3 Direct Contradictions with Reconciled Docs

| Contradiction | SCAFFOLD_BIM_NATIVE_HANDOFF.md Says | BIM_DB_RECONCILED.md + ADRs Say | Resolution |
|--------------|--------------------------------------|--------------------------------|------------|
| C1 | "ห้ามใช้ JSON blob เก็บข้อมูล BIM" (Rule 5) | ADR-012: `catalog_entries` uses JSONB for polymorphic reference data | **Adopt:** JSONB is for CATALOG only (reference data), NOT for core BIM runtime data. Runtime stays fully relational. |
| C2 | `Project.audit_log: AuditEvent[]` (embedded array) | `audit.audit_events` is a separate table in `audit` schema (ADR-008) | **Adopt:** Separate `audit` schema, append-only. Do NOT embed in project row. |
| C3 | `Space.electrical: ElectricalLayout` and `Space.fixtures: Fixture[]` (embedded in Space) | `electrical_loads`, `plumbing_fixtures` are separate runtime tables (ADR-003) | **Adopt:** Discipline data lives in per-discipline tables, referenced by `room_id`. |
| C4 | `Project.spec_versions: SpecVersion[]` (array in Project) | `project_specs` is a separate table with versioned rows (ADR-002) | **Adopt:** `project_specs` table with one row per version. No JSON array. |
| C5 | `Wall.cost_per_sqm` in TypeCatalog | BOQ prices are snapshotted in `boq_items.price_snapshot` (ADR-006) | **Adopt:** Catalog can have reference price, but authoritative BOQ price comes from snapshot at run time. |
| C6 | Code-based RBAC matrix | `admin.roles` + `admin.user_roles` tables for persistence | **Adopt:** RBAC in DB for queryability and audit, not just code constants. |
| C7 | `Set_updated_at()` not mentioned | Three Wave 0 functions defined in BIM_DB_RECONCILED.md | **Adopt:** Wave 0 includes trigger function + audit/liability insert functions. |

### 1.4 สิ่งที่ Omnia ตัดสินใจดีแล้ว (รักษาไว้ ไม่เปลี่ยน)

| Decision | Why Keep |
|----------|----------|
| D1: BIM-Native object-oriented model | Core identity — ไม่เปลี่ยน |
| D2: Type Catalog as archetype selector | Right abstraction for input explosion problem |
| D3: Property status with provenance | Essential for traceability and liability |
| D4: Document = View of Model (lazy gen) | Eliminates out-of-sync docs |
| D5: LOD progression 100→500 | Industry standard (AIA) |
| D6: 3-tier audience (Owner/Engineer/Contractor) | Clean role separation |
| D7: Persistent GUID on every object | Required for BIM compliance (ISO 19650) |
| D8: No LLM authority for pass/fail | Legal liability requires deterministic code |
| D9: Thai 4-discipline residential niche | Market differentiation |
| D10: PostgreSQL as primary DB | ADR-001 accepted |

---

## 🗄️ Part 2: What DB/Data/Model Content Exists in SCAFFOLD_BIM_NATIVE_HANDOFF.md

### 2.1 Conceptual Data Model (TypeScript — DB-mappable)

```
Project
 ├── id: UUID (PK)
 ├── name: string
 ├── owner_id: UUID (FK → users)
 ├── spec_versions: SpecVersion[] (→ project_specs table)
 ├── current_version: number
 ├── standard_profile: string
 └── audit_log: AuditEvent[] (→ audit.audit_events)

SpecVersion
 ├── version: number
 ├── parent_version: number|null
 ├── building: Building (→ floors + rooms + room_elements)
 ├── lod_level: 100|200|300|350|400|500
 ├── status: draft|preliminary|engineer_reviewed|final
 ├── created_at: timestamptz
 └── created_by: UUID

Building
 ├── id: UUID
 ├── site: Site (→ projects table or separate site table)
 ├── floors: Floor[] (→ floors table)
 └── envelope: BuildingEnvelope (→ floors table or separate)

Floor
 ├── id: UUID
 ├── floor_number: int
 ├── elevation: float (m)
 ├── height: float (m)
 ├── spaces: Space[] (→ rooms table)
 └── structural_grid: Grid (→ floors or separate)

Space (= Room)
 ├── id: UUID (Persistent GUID)
 ├── type: SpaceType (→ rooms.room_type)
 ├── name: string
 ├── area: float (computed)
 ├── boundary: Polygon (→ PostGIS GEOMETRY)
 ├── height: float
 ├── elements: Element[] (→ room_elements table)
 ├── fixtures: Fixture[] (→ plumbing_fixtures table)
 └── electrical: ElectricalLayout (→ electrical_loads table)
```

### 2.2 Property Status Pattern (DB-Ready)

```typescript
enum PropertyStatus {
  CONFIRMED = 'confirmed',        // user explicitly set
  DEFAULT = 'default',             // system inferred
  UNKNOWN = 'unknown',            // needs human input
  ENGINEER_ONLY = 'engineer_only', // licensed engineer only
  CALCULATED = 'calculated',      // derived from other properties
}

interface Property<T> {
  value: T;
  status: PropertyStatus;
  source: 'user' | 'system_default' | 'type_catalog' | 'calculation' | 'engineer';
  confidence: number;              // 0.0 - 1.0
  last_modified: timestamptz;
  modified_by: UUID;
}
```

**DB mapping decision (reconciled):** Property status stored in two ways:
1. **Per-row status** (for top-level entities): columns like `status TEXT DEFAULT 'default'` on `rooms`, `room_elements`, etc.
2. **Per-field metadata via assumptions table**: `bim.assumptions` captures field-level status/source/confidence for properties that need fine-grained tracking.

### 2.3 Type Catalog Content (Seed-Ready)

| Catalog Group | Row Count | Source |
|--------------|-----------|--------|
| Walls (W1–W3) | 3 | SCAFFOLD_BIM_NATIVE_HANDOFF.md §2.2 |
| Doors | Not seeded in doc | Conceptual only |
| Windows | Not seeded in doc | Conceptual only |
| Beams | Not seeded in doc | Conceptual only |
| Pipes | Not seeded in doc | Conceptual only |
| Spaces (room types) | Not seeded in doc | Conceptual only |
| **Electrical components** | **~140** (Mozart) | `BIM_DB_DESIGN.md` §3.1 |
| **Civil materials** | **~50** | `BIM_DB_DESIGN.md` §3.2 |
| **Sanitary fixtures** | **~60** | `BIM_DB_DESIGN.md` §3.3 |

**Note:** The handoff contains 3 wall types with real Thai data. The full catalog (~250 rows across 25+ kinds) is documented in `BIM_DB_DESIGN.md` (superseded by reconciled catalog_entries structure per ADR-012).

### 2.4 Brief Mode Defaults (Seed-Ready for Assumptions)

47 default values documented in `BriefModeService.DEFAULT_VALUES`:
- Architecture: wall_thickness_interior=100mm, exterior=200mm, ceiling_height=2700mm, floor_to_floor=3500mm, roof_overhang=1000mm
- Electrical: outlets_per_bedroom=4, per_bathroom=1, per_kitchen=8, lights_per_sqm=0.15
- Sanitary: water_demand_per_person=200L/day, reserve_days=1, septic_retention_days=1.5
- Civil: soil_bearing_default=80kPa, concrete_grade=fc24, rebar_grade=SD40

These map to `bim.assumptions` with `source='system_default'` and `status='default'`.

### 2.5 Permission Matrix (RBAC Seed Data)

| Role | Abilities | Maps To |
|------|-----------|---------|
| `owner` | View brief/canvas/docs, edit brief/canvas/space, select type/finish | `admin.roles` with `role_name='owner'` |
| `engineer` | View all, edit all, sign-off per discipline | `admin.roles` with `role_name='engineer'` |
| `contractor` | View canvas/schedule/docs only (read-only) | `admin.roles` with `role_name='contractor'` |

---

## ✅ Part 3: What Is Implementation-Useful (Can Use Directly)

### 3.1 Directly Mappable to Concrete SQL

| From Handoff | Maps To | Confidence |
|-------------|---------|------------|
| Project.id, name, owner_id | `bim.projects` | ✅ Direct |
| SpecVersion.version, lod_level, status, created_at | `bim.project_specs` | ✅ Direct |
| Floor.id, floor_number, elevation, height | `bim.floors` | ✅ Direct |
| Space.id, type, name, area, height | `bim.rooms` | ✅ Direct |
| Space.elements (Wall, Door, Window) | `bim.room_elements` | ✅ Direct |
| PropertyStatus enum (5 values) | App-level enum + DB TEXT column | ✅ Direct |
| TypeCatalog.walls with Thai data | `bim.catalog_entries` seed rows | ✅ Direct (after ADR-012 mapping) |
| 47 defaults | `bim.assumptions` seed rows | ✅ Direct |
| 3-role RBAC matrix | `admin.roles` seed rows | ✅ Direct |
| Append-only audit requirement | `audit.audit_events` design | ✅ Direct |
| Persistent GUID (Rule 3) | UUID PK per ADR-010 | ✅ Direct |

### 3.2 Patterns to Adopt with Minor Adaptation

| From Handoff | Adaptation Needed | Target |
|-------------|-------------------|--------|
| Property\<T\> confidence/source | Store in `bim.assumptions` per field, not in main table | `assumptions` table |
| LOD progression (100–500) | Column on `project_specs` + `rooms` for per-room LOD | Single column + optional per-room override |
| Document generator traceback QR | `exports` table with `design_run_id` + `spec_version` | `exports` table |
| Validation engine rules | `validation_rules` config + `validation_results` per run | ADR-007 pattern |
| Event Bus cross-discipline sync | DB-level: `design_run_id` FK on all runtime tables | FK relationship, not a message queue |

### 3.3 Dependencies Already Documented Outside Handoff

| Dependency | Document | Covers |
|-----------|----------|--------|
| Neon PostgreSQL | ADR-001 | DB choice, asyncpg, env vars |
| TypeCatalog → catalog_entries (polymorphic JSONB) | ADR-012 | Single catalog table with kind discriminator |
| Discipline-separated runtime tables | ADR-003 | Separate tables per discipline |
| Immutable design runs | ADR-005 | Status machine, no UPDATE after completion |
| BOQ price snapshots | ADR-006 | price_snapshot JSONB on boq_items |
| 3-schema namespace | ADR-009 | bim, admin, audit |
| UUID v4 strategy | ADR-010 | gen_random_uuid() |
| Room as primary BIM unit | ADR-011 | room_id FK on all discipline tables |
| Wave 0 bootstrap | BIM_DB_RECONCILED.md | First migration: schemas, auth, audit tables |
| Wave ordering (0→1→2→3→4) | BIM_DB_RECONCILED.md | Migration waves with scope per wave |
| Phase B SQL discussion boundary | PHASE_B_SQL_DISCUSSION_BRIEF.md | Unresolved SQL choices before migration |

---

## ❌ Part 4: What Is NOT Enough for SQL/Database Implementation

### 4.1 Concrete Schema Gaps

| Gap | What's Missing | Why It Blocks SQL |
|-----|---------------|-------------------|
| **Column types** | No PostgreSQL column definitions for any conceptual field | Can't write CREATE TABLE without data types |
| **Primary keys** | Conceptual `id: UUID` but no PK declaration, no default expression | Need `id UUID PRIMARY KEY DEFAULT gen_random_uuid()` |
| **Foreign keys** | `owner_id: UUID` but no FK to `users`, no ON DELETE policy | Can't create referential integrity |
| **NOT NULL constraints** | No indication of required vs optional fields | Need per-column nullable decision |
| **Unique constraints** | No unique keys beyond PK | Need for `project_specs(project_id, version)`, etc. |
| **Check constraints** | No validation rules at DB level | e.g., `lod_level IN (100,200,300,350,400,500)` |
| **Default values** | No DB-level defaults beyond conceptual | e.g., `status TEXT DEFAULT 'draft'` |
| **Indexes** | No query pattern analysis → no index strategy | Need for performance at even MVP scale |
| **Geometry column type** | `boundary: Polygon` is TypeScript — not SQL | Needs explicit geometry strategy decision (see §5.6 exception); JSONB boundary storage blocked by default |

### 4.2 Relationship Gaps

| Relationship | Handoff Says | SQL Needs |
|-------------|-------------|-----------|
| Project → Users | owner_id: UUID | FK to admin.users(owner_id), ON DELETE RESTRICT |
| Project → SpecVersions | spec_versions: SpecVersion[] | One-to-many: projects.id → project_specs.project_id |
| Floor → Spaces | spaces: Space[] | One-to-many: floors.id → rooms.floor_id |
| Space → Elements | elements: Element[] | One-to-many: rooms.id → room_elements.room_id |
| Space → Fixtures | fixtures: Fixture[] | One-to-many: rooms.id → plumbing_fixtures.room_id |
| Space → Electrical | electrical: ElectricalLayout | One-to-many: rooms.id → electrical_loads.room_id |
| Element → TypeCatalog | type_id: string | FK to catalog_entries.code, polymorphic |
| SpecVersion → DesignRuns | Not mentioned | FK from design_runs.spec_id → project_specs.id |
| DesignRun → Results | Not mentioned | FK from calc_results.design_run_id → design_runs.id |
| DesignRun → BOQ | Not mentioned | FK from boq_items.design_run_id → design_runs.id |
| DesignRun → Exports | Not mentioned | FK from exports.design_run_id → design_runs.id |
| AuditEvent → Project | Embedded in Project | FK from audit_events.project_id → projects.id |
| User → Roles | Code matrix | Junction: user_roles(user_id, role_id) |
| Catalog → Price | cost_per_sqm embedded | FK from boq_items.catalog_entry_id → catalog_entries.id (informational) |

### 4.3 Missing Entity Tables (Not in Handoff, Defined in Reconciled Docs)

| Table | Schema | Defined In | Needed By |
|-------|--------|-----------|-----------|
| `users` | admin | BIM_DB_RECONCILED.md | Wave 0 |
| `auth_sessions` | admin | BIM_DB_RECONCILED.md | Wave 0 |
| `roles` | admin | BIM_DB_RECONCILED.md | Wave 0 |
| `user_roles` | admin | BIM_DB_RECONCILED.md | Wave 0 |
| `project_members` | bim | BIM_DB_RECONCILED.md | Wave 1 |
| `catalog_entries` | bim | ADR-012 | Wave 1 |
| `design_runs` | bim | ADR-005 | Wave 3 |
| `calc_results` | bim | ADR-004 | Wave 3 |
| `validation_rules` | bim | BIM_DB_RECONCILED.md | Wave 3 |
| `validation_results` | bim | BIM_DB_RECONCILED.md | Wave 3 |
| `boq_items` | bim | ADR-006 | Wave 3 |
| `quantity_traces` | bim | BIM_DB_RECONCILED.md | Wave 3 |
| `price_books` | bim | BIM_DB_RECONCILED.md | Wave 3 |
| `price_book_items` | bim | BIM_DB_RECONCILED.md | Wave 3 |
| `design_artifacts` | bim | BIM_DB_RECONCILED.md | Wave 3 |
| `standard_profiles` | bim | BIM_DB_RECONCILED.md | Wave 3 |
| `drawing_layers` | bim | BIM_DB_RECONCILED.md | Wave 4 |
| `drawing_objects` | bim | BIM_DB_RECONCILED.md | Wave 4 |
| `project_files` | bim | BIM_DB_RECONCILED.md | Wave 4 |
| `exports` | bim | BIM_DB_RECONCILED.md | Wave 4 |
| `document_chunks` | bim | BIM_DB_RECONCILED.md | Wave 4 |
| `conversations` | bim | BIM_DB_RECONCILED.md | Wave 1 |
| `messages` | bim | BIM_DB_RECONCILED.md | Wave 1 |
| `message_attachments` | bim | BIM_DB_RECONCILED.md | Wave 1 |
| `security_events` | admin | BIM_DB_RECONCILED.md | Decision state: unresolved; must be answered before Wave 0 migration |
| `user_consents` | admin | BIM_DB_RECONCILED.md | Decision state: unresolved; must be answered before Wave 0 migration |

**Total tables not in handoff but required: 26+**
**Total tables in handoff: ~8 conceptual tables (Projects, SpecVersion, Building, Floor, Space, Element, TypeCatalog, AuditEvent)**

---

## 🔍 Part 5: Missing/Ambiguous DB Topics — Grouped Detail

### 5.1 Schema Boundaries

**What's in handoff:** No mention of PostgreSQL schemas. Everything is conceptual flat namespace.

**What's in reconciled docs:** Three schemas — `bim`, `admin`, `audit` (ADR-009).

**What's still unclear:**
- Should `catalog_entries` be in `bim` or a separate `catalog` schema? (ADR-009 says `bim` — confirmed.)
- Should `document_chunks` (RAG embeddings) be in `bim` or a separate `rag` schema? (ADR-009 says `bim` — confirmed.)
- Should future vector tables for AI memory be in `bim`?
- Schema creation order in migration: CREATE SCHEMA before CREATE TABLE.

**Decision needed before SQL:** Schema boundaries are settled in ADR-009. Confirm no exceptions.

### 5.2 Entity Model (Concrete Table Definitions)

**What's in handoff:** Conceptual TypeScript interfaces with embedded arrays.

**What's missing:**
- Every conceptual entity needs a concrete `CREATE TABLE` with:
  - Exact column names (snake_case for PostgreSQL)
  - Data types (UUID, TEXT, INT, FLOAT, TIMESTAMPTZ, JSONB, GEOMETRY)
  - NOT NULL with defaults
  - PK + FK declarations
  - CHECK constraints
  - UNIQUE constraints
  - Indexes (PK auto-index, FK indexes, functional indexes)

**Decision needed before SQL:** Per-table column definitions. Currently distributed across ADR-002 through ADR-012 and BIM_DB_RECONCILED.md — needs consolidation into one definitive spec per wave.

### 5.3 Relationships & FK Policy

**What's in handoff:** Directed arrows between conceptual objects (Space → Element, Floor → Space).

**What's missing:**
- ON DELETE policy for every FK:
  - `CASCADE` — acceptable for ownership (project→floors, project→rooms with project cascade)
  - `RESTRICT` — for safety (never auto-delete rooms that have electrical loads)
  - `SET NULL` — for optional relationships (room_id on non-room elements)
- Whether FKs are deferrable (for complex multi-row inserts)
- Circular FK risks: project → project_specs → project (no circular dependencies found)
- polymorphic FK (`source_table` + `source_id` on calc_results): no DB-level FK possible per ADR-004

**Decision needed before SQL:** Per-relationship ON DELETE policy. PHASE_B_SQL_DISCUSSION_BRIEF.md Issue #4.

### 5.4 Versioning & Immutability

**What's in handoff:** SpecVersion has version number. Conceptual array-based.

**What's missing:**
- DB function `next_project_spec_version()` to safely increment version (per ADR-002)
- Immutability rules for `design_runs`: status machine `queued → running → completed|failed` (per ADR-005)
- Whether `project_specs` rows are ever updated or only inserted (ADR-002 says inserted — versioned)
- How to handle concurrent writes to project_specs (optimistic locking with version check?)
- Soft delete policy: do we ever DELETE rows, or only set `is_active = false`?

**Decision needed before SQL:** Immutability boundary — which tables are append-only vs mutable. Confirmed:
- `project_specs`: append (new version per change)
- `design_runs`: append (new run per calculation)
- `calc_results`: append (child of immutable design run)
- `boq_items`: append (child of immutable design run)
- `audit_events`: append-only (never delete/update)
- `liability_events`: append-only
- `rooms`, `room_elements`, runtime tables: mutable (UPDATE allowed with audit trail)

### 5.5 Property Status & Provenance

**What's in handoff:** Property\<T\> pattern with source, status, confidence, timestamp.

**What's missing:**
- Whether property metadata lives in-row or in a separate `assumptions` table
- How to handle bulk properties (e.g., Wall: thickness + height + fire_rating + load_bearing all have individual statuses)
- Performance impact: 1 row in `assumptions` per property field = 10–20 rows per element

**Proposed solution (reconciled):**
- Per-entity status: a single `status TEXT` column on `room_elements`, `rooms`, etc. for the entity-level status (draft/confirmed/reviewed)
- Per-field provenance: `bim.assumptions` table with `(project_id, spec_version, table_name, row_id, field_name, value_text, status, source, confidence, modified_by, modified_at)`
- This avoids column explosion while preserving fine-grained trace for ~47 default fields + engineer-only overrides

**Decision needed before SQL:** Exact columns of `bim.assumptions` and whether all fields need per-field tracking or only the 47 defaults + engineer-only fields.

### 5.6 Geometry / Spatial Representation

**What's in handoff:** `Space.boundary: Polygon` — TypeScript conceptual.

**What's missing:**
- Whether to use PostGIS (GEOMETRY type with SRID) or a structured JSONB alternative
- Whether elevation/height is part of geometry or separate columns
- Whether room_elements (walls, doors, windows) have their own geometry or derive from room boundary + type catalog dimensions
- Whether we need spatial queries (e.g., "find all rooms within 5m of this point") at MVP
- Whether to enable PostGIS extension in initial migration

**Discussion candidates (geometry storage):**
1. **PostGIS GEOMETRY** — Full spatial support, adds extension dependency and learning curve. *Requires confirmation that PostGIS is acceptable as an extension dependency.*
2. **Defer spatial** — Start with `area_sqm FLOAT` and `height FLOAT`; no geometry column until the drawing/export wave. *Simplest path if no spatial queries are needed at MVP.*
3. **Relational vertex table** — Store room boundary as ordered (x,y) vertices in a separate table (`room_id, vertex_order, x, y`). Fully relational, satisfies the BIM core rule, but spatial queries require a PostGIS view.

> ⚠️ **UNRESOLVED EXCEPTION — Geometry Storage Strategy**
>
> **JSONB boundary storage is blocked by default.** Using JSONB for room/polygon storage conflicts with the relational-first BIM core rule (Rule 5: "No JSON blob for BIM core data") and the JSONB-only-for-catalog/reference rule (ADR-012). JSONB for BIM core geometry would require explicit project-owner approval after a structured SQL discussion — it is NOT a default or recommended option.
>
> Three canonical alternatives are currently documented as discussion candidates (see above), NONE yet selected:
>
> 1. **Area-only deferral (Wave 4)** — Use only `area_sqm FLOAT` and `height FLOAT` in Wave 1; no geometry column until the drawing/export wave. The room polygon is derived on demand by the floor-plan generator from boundary data stored elsewhere (e.g., relational vertex table).
>
> 2. **Relational vertex table** — Store room boundary as ordered (x, y) vertices in a separate `room_boundary_vertices` table with `(room_id, vertex_order, x, y)`. Fully relational, satisfies the BIM core rule without extensions, but spatial queries (ST_Contains, ST_Within) require a PostGIS view.
>
> 3. **PostGIS GEOMETRY(Polygon) from Wave 1** — Enable PostGIS extension in the initial migration and use `GEOMETRY(Polygon, 32647)` (UTM zone 47N for Thailand) for the `rooms.boundary` column. Adds an extension dependency but provides full spatial capability.
>
> **Decision required:** Pick one of the three canonical alternatives before writing any SQL that touches room boundary data. JSONB requires explicit owner approval via separate SQL discussion.

### 5.7 Catalog / Reference Data

**What's in handoff:** TypeCatalog interface with WallType[], DoorType[], etc. — conceptual with 3 Thai wall types.

**What's missing:**
- Concrete mapping of TypeCatalog kinds to `catalog_entries.kind` values
- Seed data for all ~250 rows across 25+ kinds
- Update policy: how to add/version catalog entries (is_active = false for deprecation?)
- Price in catalog vs price in price_books (ADR-006 distinction)

**Resolved in ADR-012:** `catalog_entries` is a single polymorphic table with `kind` discriminator + `data` JSONB. Runtime discipline data stays relational.

**Unresolved:** Exact `kind` enum values, seed data format, price book integration.

**Decision needed before SQL:** `kind` ENUM vs TEXT (PHASE_B_SQL_DISCUSSION_BRIEF.md Issue #2). Seed script strategy.

### 5.8 Discipline Runtime Separation

**What's in handoff:** Embedded discipline data in Space (`fixtures: Fixture[]`, `electrical: ElectricalLayout`). No separate runtime tables.

**What's resolved in ADR-003:** Six separate runtime tables:
- `electrical_loads` — per-room electrical loads (appliances, outlets, lights)
- `electrical_circuits` + `electrical_circuit_loads` — junction table for circuit grouping
- `plumbing_fixtures` — per-room sanitary fixtures (WC, lavatory, shower, etc.)
- `plumbing_segments` — pipe network edges (generated by design run)
- `structural_elements` — beams, columns, slabs, footings (generated by design run)
- `solar_components` — solar panels, inverters, mounting (Phase 2)

**What's still unclear:**
- Exact column definitions for each runtime table
- Whether runtime data is populated by user (fixtures per room) or generated by design run (pipe segments, structural elements)
- `source` column values: `'user_input' | 'template' | 'calculated' | 'imported'`

**Decision needed before SQL:** Per-discipline table specs consolidated into one place. PHASE_B_SQL_DISCUSSION_BRIEF.md should be extended or a Wave 2 spec document created.

### 5.9 Validation / Results / BOQ / Document Traceability

**What's in handoff:** Validation engine (code-based rules), Document Generator (lazy generation with traceback QR).

**What's missing:**
- Storage for validation results: `validation_results` table with `(design_run_id, rule_name, discipline, severity, status, message, affected_objects)` — not mentioned
- BOQ traceability: `quantity_traces` table with `(boq_item_id, source_table, source_id, quantity, unit, room_id)` — not mentioned
- Document export storage: `exports` table with `(design_run_id, doc_type, format, file_path, checksum, generated_at, generated_by)` — not mentioned
- Price snapshot mechanism: how/when BOQ prices are frozen — not mentioned

**Resolved in ADRs:**
- ADR-004: `calc_results` with polymorphic `source_table` + `source_id`
- ADR-005: immutable design runs
- ADR-006: `boq_items.price_snapshot` JSONB

**Decision needed before SQL:** All deferred to Wave 3 (Phase H in EXECUTION_SEQUENCE_CONVERGED.md). No need to finalize before Wave 0. But the *schema design* for these tables should be documented before Wave 3 code starts.

### 5.10 Audit / Legal Governance

**What's in handoff:** `audit_log: AuditEvent[]` on Project. Append-only requirement stated in Critical Rules.

**What's resolved in ADR-008:**
- Two tables: `audit.audit_events` (data mutations) and `audit.liability_events` (legal touchpoints)
- Both INSERT-only (no UPDATE, DELETE, TRUNCATE)
- Service-layer audit logging (not DB trigger auto-audit)
- Schema: `audit` (separate from `bim` and `admin`)

**What's still unclear:**
- Auto-trigger vs service-layer: ADR-008 recommends service-layer, but PHASE_B_SQL_DISCUSSION_BRIEF.md Issue #8 asks about trigger approach
- Whether `audit_events` captures ALL mutations or only project-mutating ones
- Whether `liability_events` is needed from Wave 0 or deferred
- GDPR "right to deletion" cannot be satisfied — need user consent documentation

**Decision needed before SQL:** Trigger vs service-layer (PHASE_B_SQL_DISCUSSION_BRIEF.md Issue #8). Scope of audit coverage.

### 5.11 Auth / RBAC / Session / Security Events

**What's in handoff:** Permission matrix in code (3 roles, action lists). No DB persistence.

**What's resolved in reconciled docs:**
- `admin.users` — core user table
- `admin.auth_sessions` — refresh token revokable sessions
- `admin.roles` + `admin.user_roles` — RBAC tables
- `admin.security_events` — login failures, suspicious activity
- `admin.user_consents` — legal disclaimer/ToS acceptance

**What's still unclear:**
- User registration flow: signup → email verification → project creation
- Password hashing algorithm (bcrypt, argon2)
- Session token format (JWT with refresh rotation)
- Whether security_events and user_consents are Wave 0 or deferred
- Role hierarchy: are roles additive? (engineer can also view owner views)
- Multi-tenant vs single-tenant data isolation (RLS)

**Decision needed before SQL:** Auth provider: FastAPI + JWT (as stated in ADR-001). Security tables deferred to Wave 0.5 or Phase B extension? PHASE_B_SQL_DISCUSSION_BRIEF.md Issue #9 (RLS on Wave 0 tables).

### 5.12 Migrations / Alembic Ordering

**What's in handoff:** No mention of migrations, Alembic, or database change management.

**What's resolved:**
- `src/database/migrations/` is the migration directory (ADR-001)
- Waves defined in BIM_DB_RECONCILED.md (0→1→2→3→4)
- Alembic initialization not yet done (PHASE_B_SQL_DISCUSSION_BRIEF.md "No SQL has been written")

**What's still unclear:**
- Single initial migration vs schema-per-migration (PHASE_B_SQL_DISCUSSION_BRIEF.md Issue #6)
- Schema creation: separate preparatory step vs in same migration as tables (Issue #5)
- Alembic naming convention (Issue #3)
- Whether to use `--autogenerate` or write manual migrations
- Multi-schema Alembic config: `version_table_schema` for per-schema version tracking
- Migration root: `src/database/migrations/` confirmed per ADR-001
- Seed data: separate seed scripts in `src/database/seeds/`

**Decision needed before SQL:** Migration ordering + naming convention. PHASE_B_SQL_DISCUSSION_BRIEF.md covers these as open issues.

### 5.13 DB Test Strategy / Full Test Plan

**What's in handoff:** No mention of database testing.

**What's needed:** **A complete DB testing strategy.** This is a major gap. See Part 9 for full test plan.

### 5.14 Indexing / Performance / Concurrency

**What's in handoff:** No mention of indexes, query performance, indexing strategy.

**What's resolved in ADRs:**
- ADR-010: FILLFACTOR = 90 recommendation for high-insert tables
- ADR-012: GIN index on `catalog_entries.data` (deferred)
- ADR-004: Index on `(design_run_id, discipline)` and `(source_table, source_id)` for calc_results

**What's still unclear:**
- Comprehensive index strategy — not defined for any table
- Whether composite indexes are needed for common query patterns (e.g., `(project_id, room_type)` on rooms)
- JSONB GIN indexes: when to add on assumption tables, calc_results input/output
- Full-text search (FTS) on project names, room names, catalog descriptions
- Partitioning strategy: do any tables need partitioning at MVP scale? (Unlikely — ~170 rows/project)
- pg_trgm extension for fuzzy search on catalog names

**Decision needed before SQL:** Per-table index strategy deferred to per-wave implementation. Wave 0 needs minimal indexes (PK auto-index + FK indexes). Wave 1 needs query pattern analysis.

### 5.15 RLS / Security / Tenant Isolation

**What's in handoff:** Permission matrix in application code. No DB-level security.

**What's needed:**
- Row-Level Security (RLS) on all bim tables: `project_id = current_setting('app.current_project_id')::uuid`
- RLS on admin tables: only admin role can read/write
- RLS on audit tables: append-only for application, read-only for reporting
- Whether to use RLS at all vs application-level filtering
- PostgreSQL roles: app_user (application credentials), admin_user (migration/admin), readonly_user (reporting)

**Decision needed before SQL:** RLS scope. PHASE_B_SQL_DISCUSSION_BRIEF.md Issue #9. Recommended: enable RLS on Wave 0 admin tables immediately (users, auth_sessions), defer bim RLS to Wave 1.

### 5.16 Seed / Reference Data

**What's in handoff:** 3 Thai wall types in code. 47 defaults in code. No DB seed strategy.

**What's needed:**
- Seed scripts in `src/database/seeds/`:
  - `001_seed_roles.py` — admin.roles (owner, engineer, contractor)
  - `002_seed_catalog.py` — bim.catalog_entries (~250 rows)
  - `003_seed_price_books.py` — bim.price_books + bim.price_book_items
  - `004_seed_standard_profiles.py` — bim.standard_profiles
  - `005_seed_defaults.py` — bim.assumptions with 47 default values
- Seed data format: Python scripts using SQLAlchemy or raw SQL INSERT
- Seed ordering: roles before users, catalog before price books, price books before BOQ
- Whether seed data is idempotent (INSERT ... ON CONFLICT DO NOTHING)

**Decision needed before SQL:** Seed script structure and idempotency pattern.

### 5.17 Retention / Archive / Legal Hold

**What's in handoff:** No mention of data retention, archiving, or legal hold.

**What's needed:**
- Retention period for audit_events: indefinite (legal requirement per ADR-008)
- Retention period for liability_events: indefinite
- Retention for design_runs: indefinite (immutable, point-in-time evidence)
- Retention for exports: indefinite (point-in-time document evidence)
- Retention for soft-deleted projects: 90 days? 1 year? Until project owner deletion request?
- Archive strategy: partition by year? move to cold storage?
- Legal hold: how to prevent deletion of specific projects under legal review

**Decision needed before SQL:** Not critical for Wave 0. Deferred to data governance policy discussion.

### 5.18 Environment / Deploy / CI

**What's in handoff:** No mention of DB environments.

**What's needed:**
- Dev DB: local PostgreSQL via Docker Compose (defined in docker-compose.yml)
- Staging DB: Neon free tier
- Production DB: Neon paid tier (compute + storage)
- CI pipeline for migrations: GitHub Actions with Alembic migration step
- Migration verification: The Alembic migration must be applied successfully as a CI step before each deploy
- Rollback strategy: A downgrade path must be defined per wave for safe rollback
- Database URL management: `.env` for dev, GitHub Secrets for CI, Neon connection pooling for prod

**Decision needed before SQL:** Not blocking — docker-compose.yml already defines PostgreSQL service. CI migration step can be added in Phase B.

---

## 🧠 Part 6: Reconciled DB Design Recommendation

### 6.1 Core Principles

```
1. PostgreSQL relational-first        → Every table has typed columns, PK, FK, constraints
2. Neon primary DB                     → Serverless Postgres with pgvector (ADR-001)
3. Schema namespaces                   → bim, admin, audit (ADR-009)
4. Room as primary BIM unit            → Every discipline row traces to rooms.id (ADR-011)
5. project_specs as source of truth    → Versioned, never chat messages (ADR-002)
6. Immutable design_runs               → New row per calculation (ADR-005)
7. Append-only audit/legal             → INSERT-only tables in audit schema (ADR-008)
8. Catalog JSONB for reference data    → catalog_entries with kind + data JSONB (ADR-012)
9. Runtime discipline data relational  → Per-discipline tables with typed columns (ADR-003)
10. Formulas in code, profiles in DB   → Python calculators, DB-stored thresholds (ADR-007)
11. Documents/results/BOQ traceable    → source_table + source_id pattern (ADR-004)
12. BOQ prices snapshotted             → price_snapshot at run time (ADR-006)
```

### 6.2 Schema Grouping

| Schema | Tables | Access Pattern | Created In |
|--------|--------|----------------|------------|
| `admin` | users, auth_sessions, roles, user_roles, security_events, user_consents | Auth/admin services only | Wave 0 |
| `audit` | audit_events, liability_events | Append-only — service layer only | Wave 0 |
| `bim` | ALL project/BIM/catalog/runtime/result/export/rag tables | Application CRUD — all user roles | Wave 1–4 |

**Note:** Future logical groups (catalog/runtime/result) live inside `bim` schema with table name prefixes or naming conventions. No additional schema namespace is needed until the system exceeds ~50 tables.

### 6.3 Recommended Conceptual Table Map

#### Wave 0 — Admin + Audit Foundation

| Table | Schema | Purpose |
|-------|--------|---------|
| `users` | admin | Core user identity (id, email, hashed_password, display_name, is_active, created_at, updated_at) |
| `auth_sessions` | admin | Refresh token management (id, user_id, refresh_token_hash, expires_at, revoked_at, created_at) |
| `roles` | admin | Role definitions (id, name, description, created_at) |
| `user_roles` | admin | User-to-role assignment (id, user_id, role_id, granted_by, created_at) |
| `audit_events` | audit | Append-only data mutation log (see ADR-008 for columns) |
| `liability_events` | audit | Append-only legal touchpoint log (see ADR-008 for columns) |

#### Wave 1 — Spec Compiler Core (LOD 100–200)

| Table | Schema | Purpose |
|-------|--------|---------|
| `projects` | bim | Root project entity (id, name, owner_id, standard_profile, status, created_at, updated_at) |
| `project_members` | bim | Multi-user project access (id, project_id, user_id, role_in_project) |
| `project_specs` | bim | Versioned single source of truth (id, project_id, version, spec_json, lod_level, status, created_by, created_at) |
| `floors` | bim | Floor hierarchy within project (id, project_id, floor_number, elevation, height, created_at, updated_at) |
| `rooms` | bim | Primary BIM unit (id, project_id, floor_id, name, room_type, area_sqm, status, created_at, updated_at) |
| `room_elements` | bim | Architectural elements (id, room_id, element_type, type_code, status, props_json, created_at, updated_at) |
| `catalog_entries` | bim | Polymorphic reference data (id, kind, code, name, description, manufacturer, model, unit, data, is_active, created_at, updated_at) |
| `assumptions` | bim | Per-field metadata for defaults/engineering review (id, project_id, spec_version, source_table, source_row_id, field_name, value_json, status, source, confidence, modified_by, modified_at) |
| `missing_inputs` | bim | Tracked missing fields per spec version (id, project_id, spec_version, table_name, row_id, field_name, reason, created_at) |
| `conversations` | bim | Separable chat sessions (id, project_id, title, created_at) |
| `messages` | bim | Chat history (NOT source of truth) (id, conversation_id, role, content, created_at) |
| `message_attachments` | bim | File references in messages (id, message_id, file_name, file_type, file_path, created_at) |

#### Wave 2 — Discipline Runtime Tables

| Table | Schema | Discipline | Purpose |
|-------|--------|-----------|---------|
| `electrical_loads` | bim | Electrical | Per-room loads (appliances, lighting, outlets) |
| `electrical_circuits` | bim | Electrical | Grouped circuits from design run |
| `electrical_circuit_loads` | bim | Electrical | Junction: circuit ←→ load |
| `plumbing_fixtures` | bim | Sanitary | Per-room fixtures (WC, lavatory, shower) |
| `plumbing_segments` | bim | Sanitary | Pipe network graph edges from design run |
| `structural_elements` | bim | Civil | Beams, columns, slabs, footings from design run |
| `solar_components` | bim | Solar | Panels, inverters, mounting (Phase 2) |

#### Wave 3 — Run / Results / BOQ

| Table | Schema | Purpose |
|-------|--------|---------|
| `design_runs` | bim | Immutable calculation run |
| `calc_results` | bim | Polymorphic result storage per run |
| `design_artifacts` | bim | Intermediate artifacts (SLD JSON, pipe graphs) |
| `standard_profiles` | bim | Versioned standard/threshold configs |
| `validation_rules` | bim | Rule definitions per standard profile |
| `validation_results` | bim | Per-rule results for a design run |
| `price_books` | bim | Versioned price collections |
| `price_book_items` | bim | Prices per catalog entry per price book |
| `boq_items` | bim | Price-snapshotted BOQ entries |
| `quantity_traces` | bim | BOQ quantity ← calculation source mapping |

#### Wave 4 — Drawing / Export / Files / Legal

| Table | Schema | Purpose |
|-------|--------|---------|
| `drawing_layers` | bim | Layer definitions per project |
| `drawing_objects` | bim | 2D geometry per design run |
| `project_files` | bim | R2/S3 file metadata |
| `exports` | bim | Exported output records per design run |
| `document_chunks` | bim | RAG embeddings with vector search |

### 6.4 Wave 0 Specific: Column-Level Guidance (Non-Executable)

The six Wave 0 tables require column definitions following these design principles. Exact SQL must be finalized during SQL discussion (PHASE_B_SQL_DISCUSSION_BRIEF.md). Below is the conceptual column guidance — not executable DDL.

**`admin.users`** — Core user identity:
- `id`: UUID primary key, recommended default `gen_random_uuid()` per ADR-010 (decision D04).
- `email`: Required, unique, TEXT type per D06 (TEXT with app-level validation).
- `hashed_password`: Required, TEXT — algorithm (bcrypt vs argon2) is app-level, not DB.
- `display_name`: Required TEXT.
- `is_active`: Boolean, default TRUE — soft deactivation flag.
- `last_login_at`: Optional TIMESTAMPTZ per D05.
- `created_at` / `updated_at`: TIMESTAMPTZ, default `now()` for created, auto-set for updated via trigger function.

**`admin.auth_sessions`** — Refresh token management:
- `id`: UUID PK, `gen_random_uuid()`.
- `user_id`: Required FK to `admin.users(id)`. ON DELETE policy: CASCADE (session is user-owned ephemeral data).
- `refresh_token_hash`: Required TEXT — hash algorithm is app concern.
- `expires_at`: Required TIMESTAMPTZ.
- `revoked_at`: Optional TIMESTAMPTZ — nullable means still valid.
- `created_at`: TIMESTAMPTZ default `now()`.

**`admin.roles`** — Static role definitions:
- `id`: UUID PK.
- `name`: Required TEXT, UNIQUE — values: 'owner', 'engineer', 'contractor'.
- `description`: Optional TEXT.
- `created_at`: TIMESTAMPTZ default `now()`.

**`admin.user_roles`** — Many-to-many user-to-role junction:
- `id`: UUID PK.
- `user_id`: Required FK to `admin.users(id)`, ON DELETE CASCADE.
- `role_id`: Required FK to `admin.roles(id)`, ON DELETE CASCADE.
- `granted_by`: Optional self-referencing FK to `admin.users(id)` — records who granted.
- `created_at`: TIMESTAMPTZ default `now()`.
- Unique constraint on `(user_id, role_id)`.

**`audit.audit_events`** — Append-only data mutation log:
- `id`: UUID PK.
- `project_id`: Optional UUID — FK to `bim.projects` added in Wave 1; nullable until then.
- `actor_user_id`: Required UUID — user who performed the action.
- `event_type`: Required TEXT — values: `'entity_created'`, `'entity_updated'`, `'entity_deactivated'`.
- `entity_type`: Required TEXT — discriminated table name: `'rooms'`, `'electrical_loads'`, etc.
- `entity_id`: Optional UUID — the row that changed.
- `before_json` / `after_json`: Optional JSONB — snapshot of changed state.
- `metadata`: Optional JSONB — extra context (HTTP method, controller, correlation ID).
- `ip_address`: Optional TEXT.
- `user_agent`: Optional TEXT.
- `created_at`: TIMESTAMPTZ default `now()`.

**`audit.liability_events`** — Append-only legal touchpoint log:
- `id`: UUID PK.
- `project_id`: Optional UUID — FK to `bim.projects` (Wave 1).
- `design_run_id`: Optional UUID — FK to `bim.design_runs` (Wave 3).
- `user_id`: Required UUID — user who triggered the legal event (disclaimer view/accept, export with warnings, etc.).
- `event_type`: Required TEXT — values: `'disclaimer_shown'`, `'disclaimer_accepted'`, `'preliminary_warning_shown'`, `'export_with_warnings'`, `'engineer_review_required'`, `'result_status_changed'`.
- `disclaimer_version`: Optional TEXT.
- `content_snapshot`: Optional JSONB — frozen copy of what was displayed/accepted.
- `accepted_at`: Optional TIMESTAMPTZ — when the user accepted (NULL if only shown).
- `ip_address`: Optional TEXT.
- `user_agent`: Optional TEXT.
- `created_at`: TIMESTAMPTZ default `now()`.

**Open questions for SQL discussion:**
- Should `audit.audit_events.before_json`/`after_json` be NOT NULL (require both) or nullable (event-type dependent)?
- Should `audit.liability_events` have a UNIQUE constraint on `(user_id, event_type, content_snapshot)` to prevent duplicate acceptances?
- Which auth algorithm for `users.hashed_password` — bcrypt (standard) or argon2id (more secure, slower)?
- Should `auth_sessions` use a composite index on `(user_id, revoked_at)` for active session queries?
- Are `audit_events` RLS-protected (admin-read-only, app-append-only) or fully open to app? (See Issue #9 in PHASE_B_SQL_DISCUSSION_BRIEF.md)

### 6.5 Conceptual Function Signatures (Bodies Deferred to SQL Discussion)

Three DB functions are identified for Wave 0. Their conceptual signatures and purpose are defined below. **Exact PL/pgSQL bodies are not resolved** — they depend on choices from the SQL discussion (PHASE_B_SQL_DISCUSSION_BRIEF.md Issues #4, #8). Below are the conceptual contracts and open questions.

**`bim.set_updated_at()`** — Trigger function:
- **Purpose**: Auto-set `updated_at` to `now()` on any row UPDATE for tables with this column.
- **Signature**: `RETURNS TRIGGER` — no explicit parameters (trigger context provides OLD/NEW).
- **Open questions**:
  - Should this be a `BEFORE UPDATE` trigger only, or also `BEFORE INSERT`?
  - Use `NEW.updated_at = now()` directly, or accept a parameter for custom timestamp?
  - SECURITY INVOKER (default) or DEFINER?
  - Attached to which tables? Just Wave 0 (admin.users) or all future bim tables with `updated_at`?

**`audit.log_audit_event()`** — Controlled audit insert:
- **Purpose**: Single point of insertion into `audit.audit_events`. Encapsulates column mapping and (optionally) adds auto-metadata (server timestamp, request ID from session context).
- **Conceptual parameters**:
  - `p_project_id UUID` — nullable until Wave 1
  - `p_actor_user_id UUID` — required
  - `p_event_type TEXT`
  - `p_entity_type TEXT`
  - `p_entity_id UUID` — nullable
  - `p_before_json JSONB DEFAULT NULL`
  - `p_after_json JSONB DEFAULT NULL`
  - `p_metadata JSONB DEFAULT NULL`
  - `p_ip_address TEXT DEFAULT NULL`
  - `p_user_agent TEXT DEFAULT NULL`
- **Return**: UUID (generated event ID).
- **Open questions**:
  - Should the function run as `SECURITY DEFINER` (bypass RLS) or `SECURITY INVOKER` (respect RLS)? (Issues #8, #9 in PHASE_B_SQL_DISCUSSION_BRIEF.md)
  - Should `created_at` be set by the function (`now()`) or by column default? (Consistency vs flexibility.)

**`audit.record_liability_event()`** — Controlled legal insert:
- **Purpose**: Single point of insertion into `audit.liability_events`. Similar wrapper pattern as above, specifically for legal/disclaimer events.
- **Conceptual parameters**:
  - `p_project_id UUID` — nullable
  - `p_design_run_id UUID` — nullable (Wave 3 FK)
  - `p_user_id UUID` — required
  - `p_event_type TEXT`
  - `p_disclaimer_version TEXT` — nullable
  - `p_content_snapshot JSONB` — nullable
  - `p_accepted_at TIMESTAMPTZ` — nullable
  - `p_ip_address TEXT DEFAULT NULL`
  - `p_user_agent TEXT DEFAULT NULL`
- **Return**: UUID (generated event ID).
- **Open questions**:
  - Same SECURITY DEFINER vs INVOKER question as `log_audit_event`.
  - Should this function enforce that `p_accepted_at` cannot be in the future? (CHECK constraint vs function validation.)
  - Should `p_content_snapshot` always be required (legal auditability) or optional (operational flexibility)?

**Design principle**: These functions serve as controlled wrappers, not as implicit triggers. ADR-008 recommends service-layer audit logging (not auto-trigger on every table), so these functions are called explicitly by application service code. The alternative (DB triggers on every mutable table) is discussed in Issue #8 of PHASE_B_SQL_DISCUSSION_BRIEF.md and is **NOT** the recommended approach for Wave 0.

---

## 🎯 Part 7: DB Decision Matrix Before SQL

### 7.1 Decision Matrix

| # | Decision | Recommendation | Why | Risk If Wrong | Finalize By |
|---|----------|---------------|-----|---------------|-------------|
| D01 | Schema creation order | CREATE SCHEMA in Wave 0 initial migration BEFORE any tables | Schema must exist before CREATE TABLE | Migration fails; rollback and reorder | SQL discussion |
| D02 | Single vs multi migration | Single schema-per-wave migration (3 migrations: Wave 0, Wave 1, Wave 2) | Clear revision history, reversible by wave | Too-large migrations hard to review; but we have only 6 tables per wave | SQL discussion |
| D03 | Alembic autogenerate | USE autogenerate for tables, MANUAL for functions/enums/extensions | Autogenerate catches drift; manual for non-table objects | Autogenerate may miss schema-level changes; review diff before commit | SQL discussion |
| D04 | UUID default | `gen_random_uuid()` for all PKs | ADR-010; consistent, no extension needed | None if PG ≥ 13 | ✅ Final |
| D05 | TIMESTAMPTZ vs TIMESTAMP | TIMESTAMPTZ everywhere | Timezone-aware; UTC stored, localized at display | TIMESTAMP without TZ causes ambiguity in audit/legal | SQL discussion |
| D06 | TEXT vs VARCHAR(n) | TEXT with app-level validation (no length constraint unless performance-critical) | Flexible; VARCHAR(n) changes require migration | No risk at MVP scale | SQL discussion |
| D07 | FK ON DELETE policy | CASCADE: ownership (project→floors→rooms). RESTRICT: safety (room→electrical_loads). SET NULL: optional (room_id on non-room elements) | Prevents orphaned data vs accidental cascade deletion | Wrong policy leads to unexpected data loss or inability to delete | SQL discussion |
| D08 | catalog_entries.kind type | TEXT (not PostgreSQL ENUM) | New kinds can be added without migration; app-layer validation | Data quality relies on app code; mitigated by `CHECK(kind IN (...))` | SQL discussion |
| D09 | Geometry type | **UNRESOLVED EXCEPTION** — see §5.6. Options: (1) defer entirely (area_sqm only), (2) relational vertex table, (3) PostGIS from Wave 1. JSONB boundary is NOT recommended (conflicts with BIM core rule). | No spatial query at MVP; all three options are additive/backward-compatible | Wrong choice blocks bidirectional floor-plan generation or adds unnecessary PostGIS dependency | SQL discussion |
| D10 | Audit trigger vs service-layer | Service-layer (explicit log_audit_event() call in service code) | More control, no recursion risk, service has context (why) | Missing coverage if developer forgets; mitigated by code review + acceptance tests | SQL discussion |
| D11 | RLS on Wave 0 tables | RLS ON for admin.users and admin.auth_sessions; RLS OFF for audit tables (app-level append-only guarantee) | Users table is security-sensitive; audit immutability via app code, not RLS | RLS misconfiguration can lock app out; mitigation: careful RLS policy design | SQL discussion |
| D12 | Seed data idempotency | All seed scripts use `INSERT ... ON CONFLICT DO NOTHING` with unique constraints | Idempotent re-runnable seeds; safe for CI/CD | Must ensure unique constraints exist before seeding | Seed script design |
| D13 | price_books versioning | Versioned by `effective_from` + `effective_to` date range; is_active = false for soft deprecation | Allows point-in-time price queries | Complicated queries for "current price"; but necessary for audit | Wave 3 planning |
| D14 | property_assumptions storage | Separate `bim.assumptions` table with (source_table, source_row_id, field_name) granularity | Avoids column explosion on main tables; flexible query | Slower than in-row status; but at MVP scale (~10 rows per room × 10 rooms = 100 assumptions) acceptable | SQL discussion |

### 7.2 Decision Scoring Method

Each decision is scored on three axes:
1. **Impact** (1–5): How many tables/features depend on this decision? 5 = affects entire schema, 1 = affects one table
2. **Reversibility** (1–5): How hard to change later? 5 = data migration required, 1 = trivial column rename
3. **Urgency** (1–5): Must finalize before next wave? 5 = blocks Wave 0, 1 = can defer to Wave 4

| Decision | Impact | Reversibility | Urgency | Priority |
|----------|--------|---------------|---------|----------|
| D01 (schema order) | 5 | 3 | 5 | **CRITICAL** |
| D02 (migration structure) | 4 | 2 | 5 | **CRITICAL** |
| D03 (autogenerate) | 3 | 4 | 3 | HIGH |
| D04 (UUID default) | 5 | 1 | 5 | **CRITICAL** |
| D05 (TIMESTAMPTZ) | 5 | 2 | 5 | **CRITICAL** |
| D06 (TEXT vs VARCHAR) | 5 | 4 | 3 | HIGH |
| D07 (FK policy) | 5 | 3 | 4 | **CRITICAL** |
| D08 (kind type) | 3 | 3 | 3 | HIGH |
| D09 (geometry) | 2 | 5 | 1 | **Decision state: unresolved; must be answered before Wave 0 migration** |
| D10 (audit trigger) | 4 | 3 | 3 | HIGH |
| D11 (RLS) | 3 | 2 | 2 | MEDIUM |
| D12 (seed idempotency) | 3 | 5 | 2 | MEDIUM |
| D13 (price versioning) | 3 | 2 | 1 | LOW (deferred) |
| D14 (assumptions storage) | 3 | 3 | 2 | MEDIUM |

**Priority legend:**
- **CRITICAL** — Must finalize before any SQL/migration code is written. Blocks Phase B.
- **HIGH** — Must finalize before Wave 1. Blocking Wave 1 spec compiler.
- **MEDIUM** — Must finalize before Wave 2. Discipline runtime depends on it.
- **LOW** — Can defer to Wave 3+.

---

## 📐 Part 8: Phase B / Wave 0 Scope and Exit Criteria

### 8.1 Wave 0 Scope

**What's included:**
- Three schema creation: `bim`, `admin`, `audit`
- Six tables:
  - `admin.users` — core user identity
  - `admin.auth_sessions` — refresh token session management
  - `admin.roles` — role definitions
  - `admin.user_roles` — user-to-role assignments
  - `audit.audit_events` — append-only data mutation log
  - `audit.liability_events` — append-only legal touchpoint log
- Three functions:
  - `bim.set_updated_at()` — trigger function
  - `audit.log_audit_event()` — controlled audit insert
  - `audit.record_liability_event()` — controlled legal insert
- Alembic initialization with multi-schema config
- Seed data:
  - `admin.roles`: owner, engineer, contractor (3 rows)

**What's explicitly excluded from Wave 0:**
- No `bim.projects` table (Wave 1)
- No `bim.rooms`, `bim.floors`, `bim.room_elements` (Wave 1)
- No `bim.project_specs` (Wave 1)
- No `bim.catalog_entries` (Wave 1)
- No runtime tables (Wave 2+)
- No RLS policies (deferred to Wave 1 or discussed in SQL discussion)
- No PostGIS extension
- No seed catalog data (Wave 1)
- No document_chunks/RAG tables (Wave 4)

### 8.2 Wave 0 Exit Criteria

| # | Criterion | Verification Method |
|---|-----------|---------------------|
| E1 | Alembic initialized with multi-schema config | `env.py` configured for bim/admin/audit schemas; configuration file is committed in `src/database/` |
| E2 | Wave 0 migration runs cleanly | Migration tool reports success; all 6 target tables exist in their respective schemas after upgrade |
| E3 | Wave 0 migration is reversible | Migration rollback removes all 6 tables; schemas optionally remain (or are removed if safe). Rollback followed by re-upgrade produces identical schema state |
| E4 | All 3 functions exist and are callable | Each function can be invoked with valid parameters and returns the expected type (trigger, UUID, UUID respectively) |
| E5 | Seed roles exist | Querying the roles table yields exactly 3 rows with names: owner, engineer, contractor |
| E6 | Audit table exists before any product mutation | Schemas `admin` and `audit` both contain their expected tables before any product data is written |
| E7 | Application can connect and read/write | Backend health check endpoint confirms DB connectivity and basic read/write |
| E8 | Migration script is committed to `src/database/migrations/` | Git log shows migration files in the correct location |
| E9 | No SQL is committed before this document is approved | Handoff validation gate |

### 8.3 What Happens After Wave 0

```
Wave 0 (Complete) → SQL Discussion Output → Wave 1 (Spec Compiler)
                       ↑
              (This document + PHASE_B_SQL_DISCUSSION_BRIEF.md)
```

The SQL discussion (referenced in PHASE_B_SQL_DISCUSSION_BRIEF.md) must resolve the 10 open issues before writing any migration code. This document provides the analyzed context for that discussion.

---

## 🧪 Part 9: Full DB Testing Strategy

### 9.1 Test Categories

| Category | Focus | When to Run | Tool/Framework |
|----------|-------|-------------|----------------|
| Unit — Repository | Single-table CRUD operations | Every PR | pytest + SQLAlchemy + asyncpg |
| Unit — Function | DB function calls (log_audit_event, set_updated_at) | Every PR | pytest + raw SQL via psycopg2 |
| Unit — Constraint | CHECK, UNIQUE, NOT NULL violations | Every PR | pytest + raw SQL |
| Integration — Multi-table | FK relationships, cascade, restrict | Every PR | pytest + fixture DB |
| Migration | Alembic upgrade + downgrade both clean | Every PR (CI) | alembic command + pytest |
| Migration — Rollback | `downgrade -1` followed by `upgrade` is clean | Release | alembic command |
| RLS | Row-level security policies work correctly | Wave-specific | pytest + multiple DB users |
| Audit | Logged mutations have correct audit events | Every PR | pytest + read audit_events |
| Performance | Query timing under expected load | Before release | pytest-benchmark + EXPLAIN ANALYZE |
| Seed | Seed scripts run idempotently | Every PR | pytest + run seed twice, compare |
| Regression | Schema changes don't break existing queries | Before release | Golden query results (frozen) |

### 9.2 Unit Test — Repository Layer

**Test file pattern**: `test_repository_<entity>.py` (one file per entity, e.g., `test_repository_users.py`).

**Acceptance criteria:**
1. **Happy-path create**: Valid fields → row inserted, returned object matches input (email, hashed_password, display_name). Defaults (is_active=True, created_at auto-set) verified.
2. **Duplicate rejection**: Duplicate unique field (email) → IntegrityError raised, no duplicate row in DB.
3. **Read by ID**: Existing UUID → full row returned. Non-existent UUID → None/not-found.
4. **Read by unique field**: Email lookup → correct user returned.
5. **Update**: Valid field change → row reflects update, `updated_at` auto-set.
6. **Deactivation (soft delete)**: `is_active = false` → user logically disabled, still exists in DB.
7. **Nullability enforcement**: Missing required field (email, hashed_password, display_name) → IntegrityError raised.

**Test intentions** (each as an independent test function):
- Test that `create` with valid input returns a row with correct email, display_name, and is_active=True.
- Test that `create` with duplicate email raises `IntegrityError` (no ambiguity: only one UNIQUE constraint failure).
- Test that `get_by_id` with non-existent UUID returns None or raises appropriate not-found exception.
- Test that `get_by_email` returns the correct user for an existing email.
- Test that soft-deactivate sets is_active=False without deleting the row.
- Test that hard-delete removes the row entirely (only if RLS permits).
- Test that a missing NOT NULL column raises IntegrityError at DB level.

### 9.3 Unit Test — DB Functions

**Test file pattern**: `test_functions_<schema>.py` (e.g., `test_functions_audit.py`).

**Acceptance criteria:**
1. **`audit.log_audit_event()`** — Calling with valid parameters inserts exactly one row into `audit.audit_events` and returns a non-null UUID. The returned UUID matches the row's PK. All provided parameter values appear correctly in the inserted row.
2. **Append-only enforcement** — After inserting an audit event via the function, a direct UPDATE on `audit.audit_events` (bypassing function) fails with a PostgreSQL error (either permission-denied via RLS, or trigger-based rejection). This tests the append-only guarantee regardless of function usage.
3. **`audit.record_liability_event()`** — Same insert-and-verify pattern as `log_audit_event`, with liability-specific fields (event_type, disclaimer_version, content_snapshot, accepted_at) mapped correctly.
4. **Null handling** — Each nullable parameter (project_id, entity_id, before_json, after_json, etc.) can be NULL without error.
5. **`bim.set_updated_at()`** — Attaching the trigger to a test table proves it fires on UPDATE and sets `updated_at` to a value different from the original. Verify both BEFORE and AFTER images.

**Test intentions** (each as an independent test function):
- Test `log_audit_event` with all fields filled, verify inserted row content.
- Test `log_audit_event` with all nullable fields as NULL, verify defaults and successful insert.
- Test `log_audit_event` returns a valid UUID, and that UUID corresponds to the actual row PK.
- Test append-only: after insert via function, direct UPDATE/DELETE on the same row fails at DB level.
- Test `record_liability_event` with legal disclaimer snapshot, verify content_snapshot is preserved.
- Test `record_liability_event` with `accepted_at` timestamp, verify it matches provided value.
- Test `set_updated_at` by inserting a row, reading `updated_at`, performing UPDATE, and confirming `updated_at` changed.
- Test `set_updated_at` does not fire on INSERT (if configured as BEFORE UPDATE only).

### 9.4 Integration Test — FK Relationships

**Test file pattern**: `test_fk_constraints.py`.

**Acceptance criteria:**
1. **CASCADE delete (user → user_roles)**: Create a user, assign a role, delete the user → the user_roles junction row is also deleted (no orphan). Querying user_roles for that user returns zero rows.
2. **RESTRICT delete (parent with children)**: Create a parent row (room), create a dependent child row (electrical_loads referencing room), attempt to delete the room → IntegrityError raised. Room is NOT deleted. Child remains.
3. **SET NULL delete (optional FK)**: Create a parent row, create a child with non-null FK to parent, delete the parent → child's FK column is set to NULL (not deleted, not error).
4. **Circular FK prevention**: Verify that no Wave 0 tables have circular FK chains (admin tables are acyclic by design).

**Test intentions** (each as an independent test function):
- Test user → user_roles cascade: delete user, verify user_roles rows for that user_id vanish.
- Test role → user_roles cascade: delete role, verify user_roles rows for that role_id vanish.
- Test self-referencing FK (granted_by): deleting a user who granted a role does NOT cascade-delete the grant (granted_by is SET NULL or RESTRICT per decision).
- Test that inserting user_roles with non-existent user_id or role_id raises FK violation immediately.

### 9.5 Migration Tests

**Test file pattern**: `test_migrations.py`.

**Acceptance criteria:**
1. **Wave 0 upgrade creates expected tables**: After applying the Wave 0 migration, schema `admin` contains tables: `users`, `auth_sessions`, `roles`, `user_roles`. Schema `audit` contains tables: `audit_events`, `liability_events`. Schema `bim` exists (created) but contains zero tables (no bim tables in Wave 0).
2. **Wave 0 upgrade registers all 3 functions**: After upgrade, the following functions are registered and callable: `bim.set_updated_at`, `audit.log_audit_event`, `audit.record_liability_event`.
3. **Wave 0 downgrade (reversible)**: After rolling back one revision from Wave 0 head, schema `admin` has zero tables and schema `audit` has zero tables. The downgrade does NOT error on dependent objects (functions must be dropped before tables).
4. **Upgrade re-entrant**: Applying the upgrade twice is idempotent — the second run is a no-op with no errors.
5. **Downgrade re-entrant**: Applying the downgrade to base twice is idempotent — the second run is a no-op with no errors.

**Test intentions** (each as an independent test function):
- Test that upgrade creates exactly the expected 6 tables in the correct schemas.
- Test that upgrade creates all 3 functions and they are callable.
- Test that downgrade removes all 6 tables without error.
- Test that downgrade removes all 3 functions (or they are cascade-dropped with tables).
- Test that upgrade+downgrade+upgrade is idempotent — schema state matches after both upgrade runs.
- Test that running upgrade on an already-upgraded DB does not cause errors.

### 9.6 RLS Tests

**Test file pattern**: `test_rls.py`.

**Acceptance criteria:**
1. **User isolation (admin.users)**: User A (authenticated via DB role/session variable) cannot SELECT from or UPDATE rows belonging to User B. RLS policy blocks cross-user access and raises a permission error.
2. **Self-access allowed**: User A can SELECT and UPDATE their own row in `admin.users`.
3. **Admin bypass**: A DB user with `BYPASSRLS` attribute (migration/superuser role) can read all rows regardless of RLS.
4. **App user boundary**: Application's DB connection role (`app_user`) respects RLS and cannot access rows outside its own scope.

**Test intentions** (each as an independent test function):
- Test that User A SELECT on User B's row raises a permission-denied error.
- Test that User A UPDATE on User B's row raises a permission-denied error.
- Test that User A SELECT on own row succeeds and returns correct data.
- Test that User A UPDATE on own row succeeds (modifies own display_name, for example).
- Test that creating a row as User A is visible only to User A.
- Test that a superuser/BYPASSRLS role can see all user rows (for admin operations).
- Test that an unauthenticated/anonymous role has no access to `admin.users` (default-deny policy).

### 9.7 Audit Coverage Test

**Test file pattern**: `test_audit_coverage.py`.

**Acceptance criteria:**
1. **Every mutable BIM table has corresponding audit logging**: For each table in the audit-required set (projects, project_specs, rooms, room_elements, electrical_loads, plumbing_fixtures, structural_elements, design_runs, boq_items), performing a CREATE or UPDATE through the application service layer must produce at least one corresponding row in `audit.audit_events`.
2. **READ-only tables do NOT trigger audit events**: Querying (SELECT) from any table must NOT produce an audit event.
3. **Audit event fields are populated**: For every mutation that triggers audit, the resulting `audit.audit_events` row must have non-null `actor_user_id`, `event_type`, `entity_type`, and `entity_id`. The `before_json` and `after_json` columns (where applicable) must contain valid JSON snapshots.
4. **NO audit event is produced for unauthenticated reads**: Anonymous or read-only access (contractor role) to BIM data does not generate audit log entries.

**Test intentions** (each as an independent test function):
- Test that creating a room via service produces an audit event with event_type='entity_created' and entity_type='rooms'.
- Test that updating a room element produces an audit event with event_type='entity_updated' and non-null before_json/after_json.
- Test that deleting (or deactivating) a room element produces an audit event with event_type='entity_deactivated'.
- Test that querying (SELECT) tables does not produce audit events — verify audit_events count is unchanged after read operations.
- Test that `actor_user_id` in the audit event matches the authenticated user who performed the mutation.

### 9.8 Performance Test

**Test file pattern**: `test_performance.py`.

**Acceptance criteria:**
1. **Single-table lookup**: Querying a user by PK (UUID) must complete within <10ms on a cold cache with a table of 1,000 users. PK index is expected to provide O(log n) lookup.
2. **FK-joined aggregation**: Querying rooms with their associated electrical loads and plumbing fixtures (LEFT JOIN across 3 tables, grouped by room) on a project with 20 rooms must complete within <100ms.
3. **Audit event insert**: Inserting an audit event (append-only) must complete within <5ms for a single row insert — the insert path is write-critical for every user mutation.
4. **Seed data migration**: Applying the Wave 0 migration to a fresh database must complete within <30 seconds (CI time budget).

**Test intentions** (each as an independent performance benchmark):
- Benchmark PK lookup on `admin.users` with pre-seeded 1,000 rows — measure p50 and p99 latency.
- Benchmark FK-joined query over rooms + electrical + plumbing — assert <100ms under 20-room project profile.
- Benchmark audit_events insert throughput — measure inserts/second for batch of 100 inserts (simulates rapid user actions).
- Benchmark migration time for Wave 0 — measure wall-clock time for applying the migration to an empty database.
- Benchmark full migration cycle — measure upgrade + downgrade + upgrade round-trip time (CI budget indicator).

### 9.9 Seed Idempotency Test

**Test file pattern**: `test_seed_idempotency.py`.

**Acceptance criteria:**
1. **Roles seed is idempotent**: Running `seed_roles` twice results in exactly 3 roles (owner, engineer, contractor) with no duplicate rows. The second run does not error, does not create unexpected rows.
2. **Role names are unchanged**: After the second run, role names are 'owner', 'engineer', 'contractor' — same as after first run. No trailing whitespace, no case changes.
3. **Seed runs cleanly on empty DB**: First run on an empty `admin.roles` table inserts exactly 3 rows with correct names.
4. **Seed runs cleanly on already-seeded DB**: Second run on the same table does not change row count (ON CONFLICT DO NOTHING prevents duplicate insert).

**Test intentions** (each as an independent test function):
- Test that `seed_roles` inserts exactly 3 rows when run on an empty `admin.roles` table.
- Test that `seed_roles` run twice produces the same row count (no duplicates).
- Test that each role name is unique in the seeded set.
- Test that the seed function is callable as a standalone Python function (not only via migration runner).

### 9.10 Regression Test (Golden Queries)

**Test file pattern**: `test_golden_queries.py`.

**Acceptance criteria:**
1. **Golden query result stability**: Against a frozen fixture database (known seed state), a fixed set of queries returns exactly the same result set every run. Any schema change that alters these results (column rename, type change, constraint addition) causes the test to fail, alerting developers to backward-incompatible schema changes.
2. **Wave 0 golden queries** (to be frozen after first successful migration):
   - Active user count against `admin.users` filtered by `is_active = true` — expected: seeded count.
   - All role names from `admin.roles` ordered alphabetically — expected: contractor, engineer, owner.
   - Audit event count from `audit.audit_events` on a fresh DB — expected: 0 (no mutations yet).
   - Table listing for schema `admin` from information schema — expected: users, auth_sessions, roles, user_roles.
3. **Golden fixture**: A known DB snapshot (PostgreSQL dump or Alembic migration + seed sequence) that produces deterministic results. The fixture must be version-controlled and updated only when schema changes are intentionally backward-incompatible (major version bump).

**Test intentions** (each as an independent test function):
- Test that role names retrieved from the roles table (ordered alphabetically) match the expected set: contractor, engineer, owner.
- Test that the list of tables in schema `audit` after Wave 0 upgrade matches the expected set: audit_events, liability_events.
- Test that the audit event count is zero before any mutation is performed (fresh DB state).
- Test that the golden fixture can be rebuilt from scratch (re-seed + re-migrate) and produces identical results to the frozen golden file.

### 9.11 Test CI Pipeline Integration

CI concept (GitHub Actions):
- Stage 1: Lint (ruff, mypy) — no DB dependency
- Stage 2: Unit tests without DB — no DB dependency
- Stage 3: DB setup — start PostgreSQL, apply migrations, run seeds
- Stage 4: DB-dependent tests — repository unit tests, function tests, integration (FK/constraints), migration (up/down), seed idempotency
- Stage 5: Golden query regression
- Stage 6: Performance (benchmark, if relevant)

Parallelization:
  - Stages 1–2 run in parallel (no DB dependency)
  - Stage 3 is sequential (DB setup)
  - Stages 4–6 run sequentially on same DB instance

---

## 🚀 Part 10: Instructions for Next AI

> **Read the following handoff context before implementing any DB/migration code:**

### 10.1 Mandatory Reading Order

1. `AGENTS.md` — File placement policy (all DB docs under `src/docs/`)
2. `src/docs/CONTEXT_INDEX.md` — Loading guide
3. `src/docs/EXECUTION_SEQUENCE_CONVERGED.md` — Phase execution order
4. `src/docs/SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` — **This document** (DB gap analysis + direction)
5. `src/docs/SCAFFOLD_BIM_NATIVE_HANDOFF.md` — Original Omnia handoff (UX/Architecture vision)
6. `src/docs/reference/BIM_DB_RECONCILED.md` — Reconciled canonical DB schema
7. `src/docs/reference/PHASE_B_SQL_DISCUSSION_BRIEF.md` — SQL discussion boundary + open questions
8. Relevant ADRs:
   - ADR-001 (Neon DB)
   - ADR-002 (Project Spec SOT)
   - ADR-003 (Discipline runtime tables)
   - ADR-004 (Result trace)
   - ADR-005 (Immutable design runs)
   - ADR-006 (BOQ price snapshots)
   - ADR-008 (Append-only audit)
   - ADR-009 (Schema namespaces)
   - ADR-010 (UUID strategy)
   - ADR-011 (Room as primary unit)
   - ADR-012 (Catalog JSONB)

### 10.2 Rules to Follow

```
1. DO NOT write SQL/Alembic code until the SQL discussion (PHASE_B_SQL_DISCUSSION_BRIEF.md) is resolved.
2. DO follow the reconciled DB design in BIM_DB_RECONCILED.md — NOT the older BIM_DB_DESIGN.md (8-table view).
3. DO respect the wave ordering: Wave 0 (auth/audit) → Wave 1 (spec core) → Wave 2 (discipline) → Wave 3 (run/BOQ) → Wave 4 (drawing/export).
4. DO NOT use a single public schema — use bim/admin/audit namespaces (ADR-009).
5. DO NOT use JSONB for core BIM data — only for catalog/reference data (ADR-012).
6. DO NOT overwrite design run results — runs are immutable (ADR-005).
7. DO NOT overwrite BOQ prices — use snapshots (ADR-006).
8. DO NOT store formulas/engineering logic in DB — use Python + DB-stored profiles (ADR-007).
9. DO make every PK a UUID with gen_random_uuid() (ADR-010).
10. DO make all timestamp columns TIMESTAMPTZ.
11. DO add audit logging to every service method that mutates project data (Wave 1+).
12. DO write seed scripts as idempotent INSERT ... ON CONFLICT DO NOTHING.

Antipatterns to AVOID:
  - Single project_items table with type discriminator ← use per-discipline tables
  - Chat messages as source of truth ← use project_specs
  - LLM as calculation authority ← use deterministic code calculators
  - Binary files in DB ← use R2/S3 + DB metadata
  - Overwriting calc results ← use immutable design runs
```

### 10.3 Suggested First Prompts for Continuation

```
Prompt 1: "Read the PHASE_B_SQL_DISCUSSION_BRIEF.md and this DB_HANDOFF document.
           Prepare a checklist of decisions that need user input before writing Wave 0 SQL."

Prompt 2: "Implement Alembic initialization for Wave 0 with multi-schema support
           (bim, admin, audit). Create env.py that handles 3 schemas."

Prompt 3: "After SQL discussion resolves the 10 open issues, implement Wave 0 migration:
           6 tables across admin and audit schemas + 3 functions + roles seed."

Prompt 4: "Write repository tests for admin.users CRUD with async SQLAlchemy."

Prompt 5: "Write migration test: verify Wave 0 upgrade creates tables,
           Wave 0 downgrade removes them, both are clean."
```

### 10.4 File Location Rules

| Item | Path |
|------|------|
| Alembic config | `src/database/alembic.ini` |
| Alembic env.py | `src/database/migrations/env.py` |
| Wave 0 migration | `src/database/migrations/versions/wave_0_bootstrap.py` |
| Seed scripts | `src/database/seeds/001_seed_roles.py` |
| DB test files | `src/backend/tests/db/` (test_repository_*.py, test_functions_*.py, test_migrations_*.py) |
| DB config | `src/backend/app/core/database.py` (already exists per ADR-001) |

---

## 🏁 Part 11: Status and Next Action

### Current Status

| Item | Status |
|------|--------|
| `SCAFFOLD_BIM_NATIVE_HANDOFF.md` analysis | ✅ Complete |
| DB content identification | ✅ Complete |
| Gap analysis (18 dimensions) | ✅ Complete |
| Contradiction reconciliation (7 items) | ✅ Complete |
| Reconciled DB design recommendation | ✅ Complete |
| Decision matrix (14 items) | ✅ Complete |
| Wave 0 scope + exit criteria | ✅ Complete |
| Full DB test strategy (9+ categories) | ✅ Complete |
| Handoff instructions for next AI | ✅ Complete |
| SQL/migration code written | ❌ NOT YET (blocked by SQL discussion) |

### Next Action

1. **นายท่าน (or Cipher):** นำเอกสารนี้ไปคุยกับ DeepSeek (หรือ AI implementer) ในการทำ SQL discussion
   - เปิดประเด็นจาก PHASE_B_SQL_DISCUSSION_BRIEF.md (10 unresolved choices)
   - ใช้ Part 7 (Decision Matrix) เป็น reference สำหรับแต่ละ decision
   - ตัดสินใจ D01–D07 (CRITICAL) ก่อนเริ่ม Wave 0
   - ตัดสินใจ D08–D10 (HIGH) ก่อนเริ่ม Wave 1

2. **Once SQL discussion is complete:**
   - Alembic init (multi-schema env.py)
   - Wave 0 migration (schemas + 6 tables + 3 functions)
   - Seed scripts (roles: owner, engineer, contractor)
   - DB test suite (repository tests + function tests + migration tests)
   - CI integration (DB test stage in GitHub Actions)

3. **Wave 1 planning (after Wave 0 complete):**
   - projects + project_specs + floors + rooms + room_elements
   - catalog_entries seed (~250 rows)
   - assumptions + missing_inputs
   - conversations + messages + message_attachments
   - Project CRUD backend service
   - Spec compiler (brief → draft spec)
   - Property status integration

---

## 📚 Part 12: Reference Documents

| # | Document | Path | Relevance |
|---|----------|------|-----------|
| 1 | SCAFFOLD_BIM_NATIVE_HANDOFF.md | `src/docs/SCAFFOLD_BIM_NATIVE_HANDOFF.md` | Original Omnia handoff — UX/Architecture vision |
| 2 | BIM_DB_RECONCILED.md | `src/docs/reference/BIM_DB_RECONCILED.md` | Reconciled canonical DB schema direction |
| 3 | PHASE_B_SQL_DISCUSSION_BRIEF.md | `src/docs/reference/PHASE_B_SQL_DISCUSSION_BRIEF.md` | SQL discussion boundary + open questions |
| 4 | BIM_DB_RATIONALE.md | `src/docs/reference/BIM_DB_RATIONALE.md` | Why each major schema decision was made |
| 5 | BIM_DB_DESIGN.md | `src/docs/reference/BIM_DB_DESIGN.md` | Early 8-table design (superseded) |
| 6 | EXECUTION_SEQUENCE_CONVERGED.md | `src/docs/EXECUTION_SEQUENCE_CONVERGED.md` | Phase execution order with agent routing |
| 7 | CONTEXT_INDEX.md | `src/docs/CONTEXT_INDEX.md` | Agent loading guide |
| 8 | ADR-001 to ADR-012 | `src/docs/adr/` | All architecture decisions |
| 9 | SCAFFOLD_database_raw_summary.txt | `src/docs/SCAFFOLD_database_raw_summary.txt` | Raw 43-table ideation (archive/rationale only) |
| 10 | SCAFFOLD_01_formula_registry.txt | `src/docs/SCAFFOLD_01_formula_registry.txt` | Formula registry seed/reference |
| 11 | SCAFFOLD_one_shot_copy.txt | `src/docs/SCAFFOLD_one_shot_copy.txt` | Full product brief (archive/rationale) |

---

*Document generated by deepseek-coder*
*Date: 2026-05-02*
*Based on analysis of: SCAFFOLD_BIM_NATIVE_HANDOFF.md, BIM_DB_RECONCILED.md, PHASE_B_SQL_DISCUSSION_BRIEF.md, ADR-001 through ADR-012, CONTEXT_INDEX.md, EXECUTION_SEQUENCE_CONVERGED.md, BIM_DB_RATIONALE.md, BIM_DB_DESIGN.md*
*For: Cipher (orchestrator) → next AI implementer*
*Project: SCAFFOLD — Thai Residential BIM Platform*

# SCAFFOLD — Thai Residential BIM Platform

## Project Identity

| Field | Value |
|-------|-------|
| **Name** | SCAFFOLD |
| **Full Name** | Thai Residential BIM Platform for ≤3 Floors |
| **Domain** | BIM-Native engineering design for Thai residential buildings |
| **Disciplines** | Architecture, Electrical, Sanitary, Civil |
| **Primary DB** | Neon PostgreSQL (ADR-001) |
| **Backend** | FastAPI + SQLAlchemy 2.0 async + Alembic |
| **AI Stack** | 4-Tier: NLP Extractor / Engineering Co-Pilot / RAG Retrieval / Governance Layer |

## Source Documents Ingested

All documents ingested from manifest `scratch/scaffold_bim_native_gsd_manifest.yml` with precedence hierarchy:

| Precedence | Document |
|------------|----------|
| 100 | SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md (SPEC) |
| 100 | ADR-001 through ADR-012 (ADR) |
| 90 | SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md (PRD) |
| 85 | reference/BIM_DB_RECONCILED.md (SPEC) |
| 80 | SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md (SPEC) |
| 80 | SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md (SPEC) |
| 75 | reference/PHASE_B_SQL_DISCUSSION_BRIEF.md (SPEC) |
| 70 | SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md (SPEC) |
| 50 | reference/BIM_DB_RATIONALE.md (DOC) |

Conflict resolution: v2 Handoff beats v1 Handoff and Appendix. ADR beats DB Handoff. SOURCE_OF_TRUTH is the router/index (canonical). Excluded: `SCAFFOLD_BIM_NATIVE_HANDOFF_v2  edit .md` (duplicate working copy), `SCAFFOLD_BIM_NATIVE_HANDOFF.md` (v1 archive).

## Locked Decisions

These are LOCKED from source docs and must NOT be reopened:

| Topic | Decision | Source |
|-------|----------|--------|
| Primary DB | Neon PostgreSQL with pgvector | ADR-001 |
| Schema namespaces | `bim` (core), `admin` (auth), `audit` (events) | ADR-009 |
| Room as primary BIM unit | Every discipline row traces to `bim.rooms.id` | ADR-011 |
| Project spec SOT | `bim.project_specs` versioned rows — NOT chat messages | ADR-002 |
| Discipline runtime tables | Separate per-discipline, fully relational | ADR-003 |
| Immutable design runs | New row per calculation; no UPDATE after completion | ADR-005 |
| Audit/legal append-only | `audit` schema; INSERT-only; no UPDATE/DELETE/TRUNCATE | ADR-008 |
| Catalog polymorphism | JSONB in `catalog_entries` for reference data only | ADR-012 |
| BOQ price snapshots | `boq_items.price_snapshot` frozen at design run time | ADR-006 |
| Formulas in code, profiles in DB | Python calculator modules; DB stores thresholds/params | ADR-007 |
| UUID PK strategy | `gen_random_uuid()` on all tables | ADR-010 |
| Architecture style | Event-driven monolith: FastAPI + Event Bus + Worker Pool | v2 Handoff |
| AI architecture | 4 tiers: NLP / Co-Pilot / RAG / Governance | v2 Handoff |
| Auth | Custom JWT RS256 + `admin.auth_sessions` | v2 Handoff |
| Frontend | React 18 + Zustand + React Query + Konva.js (2D) + Three.js (3D) | v2 Handoff |

## Unresolved Decisions

These require owner discussion before implementation:

| ID | Topic | Status | Source |
|----|-------|--------|--------|
| U01 | Geometry spatial strategy | UNRESOLVED — defer (area-only), PostGIS, or vertex table? | DB Handoff 5.6 |
| U02 | Catalog `kind` ENUM vs TEXT | UNRESOLVED — PostgreSQL ENUM vs TEXT with app validation | ADR-012 deferral |
| U03 | `source_table` allow-list mechanism | UNRESOLVED — CHECK constraint vs dedicated reference table | Phase B Brief Issue 1 |
| U04 | FK ON DELETE policies | UNRESOLVED per-relationship — v2 Handoff has partial table | Phase B Brief Issue 4 |
| U05 | RLS scope | UNRESOLVED — on admin tables only? bim tables? | Phase B Brief Issue 9 |
| U06 | Index strategy beyond PK/FK | UNRESOLVED — GIN on JSONB? Unique? Composite? | Phase B Brief Issue 5 |
| U07 | Audit trigger vs service-layer | UNRESOLVED — DB trigger vs explicit app call | Phase B Brief Issue 8 |
| U08 | Price seed verification/source policy | UNRESOLVED — verification workflow, source metadata requirements | Cross-cutting |
| U09 | Geometry JSONB override approval | BLOCKED by default — requires explicit owner approval per DB Handoff 5.6 | DB Handoff 5.6 |

## Product Scope

**IN SCOPE:**
- Thai residential buildings ≤3 floors
- 4 disciplines: Architecture, Electrical, Sanitary, Civil
- BIM-Native object-oriented UX (not form-based)
- LOD progression 100→200→300→350→400→500
- Document = View of Model (lazy generation, QR traceability)
- Property status with provenance (confirmed/default/unknown/engineer_only/calculated)
- Type Catalog as archetype selector (polymorphic JSONB)
- Tiered Edit System with Token Quotas (AI cost control)
- Engineer sign-off with liability transfer

**OUT OF SCOPE (MVP):**
- Multi-user real-time collaboration (Wave 2+)
- Internationalization beyond Thai frame (Wave 4+)
- Disaster recovery activation (post-production)
- Commercial buildings >3 floors
- HVAC discipline (future expansion)

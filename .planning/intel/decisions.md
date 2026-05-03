# Decisions (Extracted)

> Locked decisions from source docs, organized by category.

## Database

| Decision | Source | Status |
|----------|--------|--------|
| Neon PostgreSQL with pgvector | ADR-001 | LOCKED |
| 3 schema namespaces: bim/admin/audit | ADR-009 | LOCKED |
| UUID PK with gen_random_uuid() | ADR-010 | LOCKED |
| TIMESTAMPTZ for all timestamps | ADR-010 | LOCKED |
| Room as primary BIM unit | ADR-011 | LOCKED |
| project_specs is versioned SOT (not chat) | ADR-002 | LOCKED |
| Separate discipline runtime tables (typed) | ADR-003 | LOCKED |
| Immutable design_runs (new row per calc) | ADR-005 | LOCKED |
| BOQ price snapshots at run time | ADR-006 | LOCKED |
| JSONB for catalog ONLY (not runtime) | ADR-012 | LOCKED |
| Formulas in Python code, profiles in DB | ADR-007 | LOCKED |
| Append-only audit/legal tables | ADR-008 | LOCKED |
| Service-layer audit (preferred over triggers) | ADR-008 | LOCKED |
| RLS ON for admin.users/auth_sessions; OFF for audit | v2 Handoff B.2 | LOCKED |
| FK ON DELETE policies per table (table locked in v2 B.2.1) | v2 Handoff B.2.1 | LOCKED |

## Architecture

| Decision | Source | Status |
|----------|--------|--------|
| Event-driven monolith (FastAPI + Event Bus + Workers) | v2 Handoff B.1 | LOCKED |
| 4-tier AI: NLP / Co-Pilot / RAG / Governance | v2 Handoff Part C | LOCKED |
| Tier 4 governance layer is rule-based (no LLM) | v2 Handoff C.5 | LOCKED |
| Custom JWT RS256 + admin.auth_sessions | v2 Handoff B.3.1 | LOCKED |
| Frontend: React 18 + Zustand + React Query + Konva/Three | v2 Handoff B.4 | LOCKED |
| Real-time via WebSocket (typed) | v2 Handoff B.4 | LOCKED |
| Async document generation with content-hash cache | v2 Handoff E | LOCKED |

## Product

| Decision | Source | Status |
|----------|--------|--------|
| BIM-Native object-oriented UX (not form-based) | v1 D1 → v2 adopted | LOCKED |
| Thai residential ≤3 floors, 4 disciplines | v1 D8 → v2 adopted | LOCKED |
| Document = View of Model (lazy generation) | v1 D5 → v2 adopted | LOCKED |
| LOD progressive 100→500 | v1 D6 → v2 adopted | LOCKED |
| Property Status pattern (5 states) | v1 D7 → v2 adopted | LOCKED |
| 3-tier audience (Owner/Engineer/Contractor) | v1 D4 → v2 adopted | LOCKED |
| Mozart wins for Electrical; v2 wins elsewhere | v2 Part J | LOCKED |
| Tiered Edit System with Token Quotas | v2 Part F | LOCKED |
| AI never decides pass/fail or outputs final numbers | v2 C.3 | LOCKED |
| AI must cite sources (RAG-grounded) | v2 C.3 | LOCKED |

## Unresolved (Needing Owner Decision)

| # | Topic | Options | Blocks |
|---|-------|---------|--------|
| U01 | Geometry strategy | Defer (area-only) / PostGIS / Vertex table | Phase 5 |
| U02 | Catalog kind ENUM vs TEXT | PostgreSQL ENUM / TEXT + app validation | Phase 3 |
| U03 | source_table allow-list | CHECK constraint / dedicated reference table | Phase 3 |
| U04 | FK policies (remaining) | CASCADE / RESTRICT / SET NULL per relationship | Phase 1 |
| U05 | RLS scope | admin only / bim + admin | Phase 1 |
| U06 | Index strategy beyond PK/FK | Per-wave decision | Phase 1+ |
| U07 | Audit trigger vs service-layer | DB trigger / explicit app call | Phase 1 |
| U08 | Price seed verification | Verification workflow definition needed | Phase 2 |
| U09 | Geometry JSONB override | Blocked by default — needs explicit owner approval | Phase 5 |

---
title: "SCAFFOLD BIM Native — Source of Truth Cache / Persistent Index"
created: "2026-05-02"
updated: "2026-05-02"
status: canonical
type: source-of-truth-cache
tags: [core, bim-native, loading-guide, agents, source-of-truth]
importance: highest
supersedes: "SCAFFOLD_BIM_NATIVE_HANDOFF.md (v1)"
reconciles-with:
  - SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md
  - SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md
  - SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md
  - SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md
  - SCAFFOLD_BIM_NATIVE_HANDOFF.md
  - CONTEXT_INDEX.md
---

# SCAFFOLD BIM Native — Source of Truth Cache / Persistent Index

> **Second Brain cache entry.** Agents must load this file first for all
> SCAFFOLD BIM Native design tasks. Prevents broad-scans of unrelated docs.
>
> **From now on, BIM Native design work MUST prioritize documents in the
> hierarchy defined below.** v2 supersedes v1. Appendices support v2.
> DB Handoff is a clean draft, not formally reviewed.

---

## Hierarchy of Authority (Source of Truth Order)

| Rank | File | Role | When to Load |
|------|------|------|--------------|
| **1** | `SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md` | **This file.** Route to the right doc. Cache/index. | **Always** — first for any BIM Native task. |
| **2** | `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` | **Primary master source.** Definitive architecture, AI tiers, system wiring, edit governance, implementation roadmap. Supersedes v1. | Architecture design, AI system design, backend/frontend wiring, edit model, cost control, implementation planning, Open Decisions (Part I). |
| **3** | `SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md` | **Supporting detail.** Recovered v1 code examples, catalog by discipline, agentic RAG architecture, golden test case. | When implementing data model interfaces, type catalog, RAG pipeline details, infra/devops config, test planning. |
| **4** | `SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` | **Operational concerns.** DR, auth/onboarding, collaboration, error handling, i18n, observability, legal/compliance. | Wave 0/1 onboarding design, Wave 2 collaboration, Wave 1+ error handling, observability, pre-launch legal review. |
| **5** | `SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` | **DB gap analysis.** 12-part DB analysis from deepseek-coder. **Clean draft — not formally reviewed.** 14 decisions, some unresolved. | SQL discussion, Wave 0 migration planning, DB decision matrix review. Must cross-reference with v2 Part B.2 and ADRs. |
| **6** | `SCAFFOLD_BIM_NATIVE_HANDOFF.md` | **v1 archive / rationale.** UX/architecture vision, conceptual data model, Property\<T\>, TypeCatalog, Persistent GUID. | When investigating the "why" behind v2 decisions, historical context, v1 UX patterns. |

### ⚠️ DO NOT USE as Source of Truth

| File | Reason |
|------|--------|
| `SCAFFOLD_BIM_NATIVE_HANDOFF_v2  edit .md` | Duplicate working copy of `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md`. Identical content. Do not load. Do not delete unless owner explicitly requests. |

---

## Routing Table — When to Load Which Doc

| Task / Question | Load These (in order) | Do NOT Load |
|----------------|----------------------|-------------|
| "What is the overall BIM Native architecture?" | 1. SOURCE_OF_TRUTH → 2. v2 Handoff (Part B) | Raw logs, v1, old specs |
| "Design the AI system" | 1. SOURCE_OF_TRUTH → 2. v2 Handoff (Part C) → 3. Appendix v2 (agentic RAG) | Mozart codebase (reference only) |
| "Design the database schema" | 1. SOURCE_OF_TRUTH → 2. v2 Handoff (Part B.2) → 3. DB_HANDOFF → 4. ADRs + BIM_DB_RECONCILED | Raw logs, v1 |
| "Implement a frontend feature" | 1. SOURCE_OF_TRUTH → 2. v2 Handoff (Part B.4) → 3. Appendix v2 (UI/UX specs, recovered v1 types) | Old specs, Mozart forms |
| "Implement an API endpoint" | 1. SOURCE_OF_TRUTH → 2. v2 Handoff (Part B.3) → 3. v2 Handoff (Part D, E) | v1, raw logs |
| "Set up deployment/infra" | 1. SOURCE_OF_TRUTH → 2. Appendix v2 (Infrastructure section) → 3. Appendix v2.1 (Observability) | v1, raw logs |
| "Design auth/onboarding flow" | 1. SOURCE_OF_TRUTH → 2. Appendix v2.1 (Section I) | v2 main handoff (brief mention only) |
| "Plan testing strategy" | 1. SOURCE_OF_TRUTH → 2. Appendix v2 (Golden Test Case) → 3. DB_HANDOFF (test plan) | v1 |
| "Understand legacy/v1 decisions" | 1. SOURCE_OF_TRUTH → 2. v1 Handoff | (v1 is archive only) |
| "Review open decisions / blockers" | 1. SOURCE_OF_TRUTH → 2. v2 Handoff (Part I) → 3. DB_HANDOFF (decision matrix) | v1 |
| "Need to know something about BIM Native — help me find it" | SOURCE_OF_TRUTH only (route from here) | Everything else until routed |

---

## Cache Summary

### Product Goal

Thai Residential BIM Platform covering 4 disciplines (Architecture, Electrical,
Sanitary, Civil) for houses ≤ 3 floors. BIM-Native, NOT Mozart 2.0. Object-based
UX, NOT form-based. Document = View, NOT source of truth.

### Architecture Locks (Decided in v2, do NOT reopen)

| Topic | Locked Decision | Source |
|-------|----------------|--------|
| Architecture style | Event-driven monolith (FastAPI + Service Layer + Event Bus + Worker Pool) | v2 B.1, B.3 |
| Database | PostgreSQL multi-schema: `bim/` (core), `admin/` (auth), `audit/` (events) | v2 B.2 |
| Property storage | Separate `bim.assumptions` table (NOT in-row) | v2 B.2, D14 |
| Document storage | Lazy generation + content-hash cache + R2/S3 metadata | v2 B.3, E |
| AI architecture | 4 Tiers: NLP Extractor / Engineering Co-Pilot / RAG Retrieval / Governance Layer | v2 C |
| Edit model | Tiered Edit System with Token Quotas | v2 F |
| Frontend | React 18 + TS + Zustand + React Query + Konva.js (2D canvas) | v2 B.4 |
| WebSocket | Real-time model events (not polling) | v2 B.3.3 |
| Auth | RBAC (owner, engineer, viewer) | v2 B.3.1 |
| Mozart integration | Mozart wins for Electrical; v2 wins everywhere else | v2 Part J |

### DB Direction (from v2 B.2 + DB Handoff)

- PostgreSQL multi-schema: `bim/` (core), `admin/` (auth), `audit/` (events)
- Core entity chain: Project → SpecVersion → Building → Floor → Space → Element
- Properties: separate `bim.assumptions` table with Property<T> pattern, provenance fields (source, confidence, timestamp)
- Catalog: discipline-specific tables with shared polymorphism strategy
- Geometry: unresolved — PostGIS vs deferred vs vertex table (see DB_HANDOFF decision matrix)
- ADRs: ADR-001 through ADR-012 are canonical DB decisions
- 14 DB decisions in DB_HANDOFF decision matrix; multiple UNRESOLVED

### UI/UX Direction

- Object-Oriented UX — user works on objects (walls, doors, rooms), not forms
- 4 main views: Brief (Chat), Canvas (2D/3D), Schedule (Table), Engineer Review
- Document Center for generation/download
- Type Catalog: discipline-specific templates with inheritance
- Property Status Pattern: confirmed / default / unknown / engineer_only / calculated — with provenance

### AI Architecture (4 Tiers)

| Tier | Name | Function |
|------|------|----------|
| 1 | NLP Extractor | Extract structured data from natural language (Mozart legacy) |
| 2 | Engineering Co-Pilot | Explain warnings, suggest alternatives, answer questions |
| 3 | RAG Retrieval | Search standards/examples with citation, re-ranking |
| 4 | Governance Layer | Pre-validate edits, estimate cost, check quotas |

### Operational Concerns (v2.1 coverage)

| Topic | Priority | Wave |
|-------|----------|------|
| Auth & Onboarding | CRITICAL | Wave 0/1 |
| Multi-user Collaboration | CRITICAL — design before Wave 2 | Wave 2 |
| Error Handling | HIGH | Wave 1+ |
| i18n | HIGH (frame), full Wave 4+ | Wave 1 frame |
| Observability | HIGH | Wave 1+ |
| DR & Backup | OPTIONAL — defer until users exist | Post-launch |
| Legal & Compliance | MEDIUM — before public launch | Pre-launch |

### Open Decisions (from v2 Part I + DB Handoff)

| ID | Topic | Status | Owner |
|----|-------|--------|-------|
| D01-D14 | DB decision matrix items | Multiple UNRESOLVED | Owner |
| D01 | Geometry spatial strategy (PostGIS / defer / vertex) | UNRESOLVED | Owner |
| — | Catalog JSONB schema shapes | Deferred to SQL discussion | — |
| — | FK policies, index strategy, RLS design | Deferred to SQL discussion | — |
| — | Exact Wave 0 migration ordering | Pending SQL discussion | — |
| — | Full test suite for data model | Pending implementation | — |

---

## Conflict Resolution Policy

| Situation | Rule |
|-----------|------|
| v2 contradicts v1 | **v2 wins.** v1 is archive/rationale only. |
| Appendix contradicts v2 main handoff | **v2 main handoff wins.** Appendix is supporting detail. |
| v2.1 contradicts v2 or Appendix | **v2 main handoff wins** for architecture. v2.1 extends operations only. |
| DB Handoff contradicts v2 | **v2 wins for architecture/UX.** DB Handoff provides DB gap analysis; cross-reference with ADRs. |
| DB Handoff contradicts an ADR | **ADR wins** (ADR-001 through ADR-012 are canonical DB decisions). |
| Any question not covered here | **Add to Open Decisions list. Do not invent.** |
| Conflict with Mozart pattern | **Mozart wins for Electrical; v2 wins elsewhere.** |
| New unknown topic | Add to Open Decisions list; do not fabricate. |

---

## Broad-Scan Prohibition

> **Do NOT broad-scan docs by default.**
>
> For all SCAFFOLD BIM Native design tasks, agents MUST:
> 1. Load `SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md` **first.**
> 2. Route to the specific doc(s) via the Routing Table above.
> 3. Load ADRs + BIM_DB_RECONCILED **only** when the task explicitly asks for
>    DB/architecture details.
>
> Files outside the BIM Native series (ACA Mozart docs, old specs, raw logs,
> raw ideation logs) are archive/rationale only and must NOT be loaded
> unless the task explicitly references them.

---

## GSD Prerequisite Note — Not Formal GSD Output

> **Formal GSD workflow cannot produce canonical GSD output for SCAFFOLD
> BIM Native series at this time.**
>
> **Root cause:** `.planning/` directory is not present at project root.
> Formal GSD requires:
> - `.planning/PROJECT.md` — project definition
> - `.planning/ROADMAP.md` — milestone/phase map
> - `.planning/REQUIREMENTS.md` — UAT criteria
> - `.planning/STATE.md` — execution state
>
> **Recommended future GSD command (once prerequisites exist):**
> ```
> /gsd-ingest-docs
> ```
> This command scans existing docs (including these BIM Native files),
> classifies them, synthesizes context, and bootstraps the `.planning/`
> structure. Run from project root after `.planning/` base is established.
>
> **For now:** Use this SOURCE_OF_TRUTH cache as the canonical routing layer.
> All BIM Native design work proceeds using v2 Handoff as primary source.
> GSD workflow integration is deferred until owner initializes `.planning/`.

---

## Related

- [CONTEXT_INDEX.md](CONTEXT_INDEX.md) — Canonical context loading guide for all agents
- [AGENTS.md](../../AGENTS.md) — Agent Constitution: file placement, naming, forbidden
- [SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md](SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md) — Primary master source
- [SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md](SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md) — Supporting appendix
- [SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md](SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md) — Operational appendix
- [SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md](SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md) — DB gap analysis (clean draft)
- [SCAFFOLD_BIM_NATIVE_HANDOFF.md](SCAFFOLD_BIM_NATIVE_HANDOFF.md) — v1 archive/rationale
- [EXECUTION_SEQUENCE_CONVERGED.md](EXECUTION_SEQUENCE_CONVERGED.md) — Canonical phased execution order
- [reference/BIM_DB_RECONCILED.md](reference/BIM_DB_RECONCILED.md) — Canonical DB/BIM schema direction

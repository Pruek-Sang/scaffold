---
title: "SCAFFOLD — Canonical Context Index for Agents"
created: "2026-05-02"
updated: "2026-05-02"
status: canonical
type: context-index
tags: [core, loading-guide, agents]
importance: core
---

# SCAFFOLD — Context Loading Guide for Agents

> **Start here.** This table tells every agent which files to load and when.
> Raw logs are archive/rationale — never source of truth.

## Loading Table

| File | Purpose | Load When | Authority | Token Priority |
|------|---------|-----------|-----------|----------------|
| `AGENTS.md` | Agent Constitution: file placement, naming, forbidden | **Always** — first file | **Canonical** | Highest |
| `src/docs/SECOND_BRAIN_AGENT_OS.md` | Agent OS 3-layer operating model | Always — before cross-tool tasks | **Canonical** | Highest |
| `src/docs/DEEPSEEK_ROLE_CONTRACT.md` | DeepSeek role definitions + ECC/Matt Pocock annex | Always — DeepSeek tasks | **Canonical** | Highest |
| `src/docs/CONTEXT_INDEX.md` | **This file** — loading guide | Always | **Canonical** | Highest |
| `src/docs/reference/BIM_DB_RECONCILED.md` | Canonical DB/BIM schema direction | **All DB/BIM work** | **Canonical** | High |
| `src/docs/reference/BIM_DB_RATIONALE.md` | Rationale behind schema decisions | When questioning why schema is designed this way | **Canonical** | High |
| `src/docs/adr/ADR-*.md` | Architecture Decision Records | When implementing or changing that decision area | **Canonical** | High |
| `src/docs/reference/BIM_DB_DESIGN.md` | Lightweight BIM DB design (8-table view) | **After** BIM_DB_RECONCILED.md — for historical context | **Superseded** (reconciled into BIM_DB_RECONCILED) | Medium |
| `src/docs/SCAFFOLD_one_shot_copy.txt` | Full product/architecture/UI/roadmap brief | For product overview context | **Archive / Rationale** | Medium |
| `src/docs/SCAFFOLD_database_raw_summary.txt` | 43-table DB ideation log | For historical DB rationale | **Archive / Rationale** | Low — reference only |
| `src/docs/SCAFFOLD_raw_ideation_log.txt` | Raw product ideation | For understanding the "why" behind decisions | **Archive / Rationale** | Low — reference only |
| `src/docs/50_LLM_WIKI/database_application_usage_map.md` | Live DB audit + Supabase MCP findings | When referencing legacy schema patterns | **Archive / Rationale** | Low — reference only |
| `src/docs/50_LLM_WIKI/repomix-context-packer.md` | Repomix usage policy | When packing context for complex tasks | **Canonical** | High |
| `src/docs/50_LLM_WIKI/claude-opus-operating-contract.md` | Claude Opus advisor contract | When invoking Claude Opus for review | **Canonical** | High |
| `src/docs/EXECUTION_SEQUENCE_CONVERGED.md` | Canonical phased execution order + agent routing rule | **Always** — before any implementation work | **Canonical** | Highest |
| `src/docs/SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md` | **BIM Native source-of-truth cache/index** — routes to correct handoff doc, conflict policy, hierarchy of authority | **Always** — first for any SCAFFOLD BIM Native design task | **Canonical** | Highest |
| `src/docs/SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` | BIM Native primary master source — definitive architecture, AI 4 tiers, system wiring, backend/frontend, edit governance | After SOURCE_OF_TRUTH for BIM Native design/architecture tasks | **Canonical** (supersedes v1) | High |
| `src/docs/SCAFFOLD_BIM_NATIVE_APPENDIX_v2.md` | Supporting appendix to v2: code examples, catalog, agentic RAG, golden test case | After v2 handoff when implementing models/RAG/testing | **Canonical** (supporting) | High |
| `src/docs/SCAFFOLD_BIM_NATIVE_APPENDIX_v2_1.md` | Operational appendix: DR, auth/collaboration, error handling, i18n, observability, legal | When designing auth/onboarding/collab/observability | **Canonical** (operational extension) | High |
| `src/docs/SCAFFOLD_BIM_NATIVE_DB_HANDOFF.md` | DB gap analysis from deepseek-coder — 12 parts, 14 decisions | After v2 B.2 + ADRs for SQL discussion/Wave 0 migration | **Clean draft** — not formally reviewed | Medium |
| `src/docs/SCAFFOLD_BIM_NATIVE_HANDOFF.md` | v1 BIM Native handoff — UX/architecture vision, conceptual data model | When investigating v2 rationale / historical context only | **Archive / Superseded** | Low |
| `src/docs/reference/PHASE_B_SQL_DISCUSSION_BRIEF.md` | Phase B SQL discussion stop-point brief | When preparing for SQL/migration work | **Canonical** | High |

## BIM Native Series Loading Rule (Mandatory)

> **For all SCAFFOLD BIM Native design tasks:**
> 1. Load `SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md` **first.**
> 2. Route to the correct handoff doc (v2, appendix, DB handoff) via its routing table.
> 3. Do NOT broad-scan docs by default — only load BIM Native series files +
>    ADR/DB docs when the task explicitly asks for DB/architecture details.
> 4. v2 supersedes v1. Appendices support v2. DB Handoff is clean draft.
> 5. See SOURCE_OF_TRUTH for full conflict resolution policy.

## Source-of-Truth Rules

| Domain | Source of Truth | NOT Source of Truth |
|--------|----------------|---------------------|
| Project spec | `project_specs` (versioned) | Chat messages, raw prompt |
| BIM schema direction | `BIM_DB_RECONCILED.md` + ADRs | `*_raw_*.txt` logs |
| Formulas | Code (Python calculator modules) | DB, LLM output |
| Catalog data | DB (`catalog_entries` via seed + admin) | Code, YAML |
| Price data | DB (`price_books` + `price_book_items`) | Hardcoded values |
| Standard profiles | DB + code (rule logic in code, thresholds in DB) | LLM authority |
| Audit trail | DB (`audit_events`, append-only) | Any mutable table |
| Agent behavior | `AGENTS.md` + agent operating contracts | Conversation memory |

## Quick Navigation

- **New to SCAFFOLD?** Start with AGENTS.md → CONTEXT_INDEX.md → EXECUTION_SEQUENCE_CONVERGED.md → BIM_DB_RECONCILED.md
- **Working on BIM Native design?** Start with SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md → route to v2 handoff / appendix — do NOT broad-scan
- **Implementing DB schema?** Start with BIM_DB_RECONCILED.md + relevant ADRs + PHASE_B_SQL_DISCUSSION_BRIEF.md
- **Building a frontend feature?** Start with AGENTS.md → relevant discipline doc
- **Debugging a decision?** Start with BIM_DB_RATIONALE.md + raw_ideation_log for context
- **Reviewing changes?** Load AGENTS.md + relevant contract docs
- **Starting Phase B (Wave 0 DB Bootstrap)?** Read PHASE_B_SQL_DISCUSSION_BRIEF.md first — SQL discussion required before migration

## Phase B Boundary Rule

> **Stop before SQL.** All Phase B Wave 0 schema design is documented in `BIM_DB_RECONCILED.md` and supporting ADRs. The actual `CREATE TABLE`, `CREATE FUNCTION`, and Alembic migration code must NOT be written until the SQL discussion (referenced in `PHASE_B_SQL_DISCUSSION_BRIEF.md`) completes.
>
> The SQL discussion covers: column types, constraints, FK policies, index strategy, function signatures, migration ordering, enum definitions, and the `source_table` allow-list mechanism. No SQL code is committed before this discussion.

## Related

- [AGENTS.md](../AGENTS.md)
- [EXECUTION_SEQUENCE_CONVERGED.md](EXECUTION_SEQUENCE_CONVERGED.md)
- [BIM_DB_RECONCILED.md](reference/BIM_DB_RECONCILED.md)
- [BIM_DB_RATIONALE.md](reference/BIM_DB_RATIONALE.md)
- [PHASE_B_SQL_DISCUSSION_BRIEF.md](reference/PHASE_B_SQL_DISCUSSION_BRIEF.md)
- [ADR-011: Room as Primary BIM Unit](adr/ADR-011-room-as-primary-bim-unit.md)
- [ADR-012: Catalog Polymorphism JSONB](adr/ADR-012-catalog-polymorphism-jsonb.md)

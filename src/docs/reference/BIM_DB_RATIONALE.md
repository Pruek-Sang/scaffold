---
title: "SCAFFOLD — BIM / DB Schema Rationale"
created: "2026-05-02"
updated: "2026-05-02"
status: canonical
type: reference
tags: [bim, database, rationale, decisions]
importance: core
---

# BIM / DB Schema Rationale

> **Why each major schema decision was made.**
> Read when questioning the design. For implementation details, see `BIM_DB_RECONCILED.md` + ADRs.

---

## 1. Data Pollution — Why Discipline-Separated Tables

**Problem:** If electrical loads, plumbing fixtures, and structural elements live in one table with a type discriminator, you get:

- Columns that are meaningful for one discipline but `NULL` for all others.
- No database-enforced constraints (e.g., `power_watts` is required for loads but meaningless for pipes).
- ORM models that are either anemic (one generic model) or require Single Table Inheritance with complex mapping.
- BOQ trace and drawing object queries that require filtering by type on every access.

**Decision:** Separate tables per discipline (see ADR-003). Each table has typed columns specific to its domain. Cross-cutting columns (`project_id`, `room_id`, `design_run_id`, `created_at`) are shared.

**Source:** `SCAFFOLD_database_raw_summary.txt` §4 (Data Pollution Problem) and `BIM_DB_DESIGN.md` §2 (which proposed the simpler but risky single-`loads` table approach — that approach is superseded).

---

## 2. Chat Is Not Source of Truth — Why Versioned project_specs

**Problem:** If the system treats chat messages or raw prompts as the authoritative project spec, there is no versioning, no diff capability, and no way to prove what the spec was at the time of calculation. LLM outputs are inherently non-deterministic and should never serve as the engineering record.

**Decision:** `project_specs` is the single versioned source of truth (see ADR-002). Chat messages and prompts are inputs to the spec compiler — the compiler produces a structured `spec_json` that is versioned with each mutation.

**Source:** `SCAFFOLD_raw_ideation_log.txt` §19 (Product Rule #1: "Prompt is input, not source of truth") and `SCAFFOLD_database_raw_summary.txt` §1 (Principle #4: "Message is not source of truth").

---

## 3. Formulas in Code, Not DB

**Problem:** Engineering formulas in the database (as SQL functions or JSON config) cannot be:

- Unit tested with standard test frameworks.
- Version controlled (git diff, PR review).
- Debugged with breakpoints and stack traces.
- Profiled for performance bottlenecks.

**Decision:** All formula logic lives in Python calculator modules (see ADR-007). The DB stores profile parameters and thresholds that are configurable without code deployments.

**Source:** `SCAFFOLD_database_raw_summary.txt` §3 (Hardcode vs DB), §10 (Functions not in DB), and `SCAFFOLD_one_shot_copy.txt` §19 (Formula Plugin Registry).

---

## 4. Catalog JSONB vs. Runtime Relational

**Problem:** Catalog entries (materials, components, fixtures) need flexible schemas — a cable has different properties than a pump, which has different properties than a beam. Normalizing each component type into its own table would create 25+ reference tables. Conversely, using JSONB for runtime data makes traceability, validation, and calculation impossible.

**Decision:**

- **Catalog** — polymorphic JSONB (`catalog_entries` with `kind` discriminator + `data` JSONB). Flexible, extensible, no schema migration for new component types. Suitable for reference data with 250-500 rows.
- **Runtime** — relational, per-discipline tables. Typed columns for typed data.

**Source:** `BIM_DB_DESIGN.md` §1 (Core Philosophy: Polymorphic Catalog) and `SCAFFOLD_database_raw_summary.txt` §1 (Hybrid Schema principle).

---

## 5. BOQ Trace — Why Every Item Knows Its Source

**Problem:** A BOQ item shows "PVC pipe 50mm = 18m" but nobody knows which rooms or calculations produced that quantity. When an engineer questions the number, the system cannot answer.

**Decision:** Every `boq_item` has `source_table` + `source_id` pointing to the originating runtime row (or calc result). Additionally, `quantity_traces` breaks down a BOQ quantity per source room/formula (e.g., bathroom_1F: 5m, bathroom_2F: 6m, kitchen: 4m, allowance: 3m = 18m total).

**Source:** `SCAFFOLD_one_shot_copy.txt` §5 (Result Dashboard: "ทุก BOQ item ต้อง trace ได้") and `SCAFFOLD_database_raw_summary.txt` §5 (Table Groups F: `quantity_traces`).

---

## 6. Price Snapshots — Why Not Lock to Price Book FK

**Problem:** If BOQ prices come from a FK to `price_book_items`, updating the price book (e.g., new supplier, inflation adjustment) retroactively changes all past project BOQs. This is unacceptable for contracts, bids, and audits.

**Decision:** Each `boq_item` snapshots the unit price at design run time (see ADR-006). The FK is preserved for analytical queries, but the authoritative price is the snapshot.

**Source:** `SCAFFOLD_one_shot_copy.txt` §22 (Price/Catalog Policy) and `SCAFFOLD_database_raw_summary.txt` §14 (Catalog / Price / History).

---

## 7. Audit / Legal — Why Append-Only

**Problem:** If audit events can be deleted or updated, the system cannot defend its outputs in a dispute. Legal liability requires immutable evidence of what was shown, accepted, and exported.

**Decision:** Two append-only tables (`audit_events`, `liability_events`) in a separate `audit` schema (see ADR-008). INSERT-only. No UPDATE, no DELETE, no TRUNCATE.

**Source:** `SCAFFOLD_database_raw_summary.txt` §1 (Principle #5: "Audit log ต้อง append-only") and §13 (Legal/Liability Strategy).

---

## 8. Token Saving — Schema As Context Compressor

**Problem:** When feeding context to LLM agents (Cipher, DeepSeek, reviewers), verbose schema descriptions waste tokens. Without a canonical reference, agents repeatedly re-read raw ideation logs (~900 lines) and raw DB summaries (~1300 lines) to understand the design.

**Decision:** `BIM_DB_RECONCILED.md` serves as the **token-efficient canonical reference** (~300 lines). Agents load this + relevant ADRs (each ~30-50 lines) instead of re-reading raw logs. Raw logs are archived as rationale-only and marked low-token-priority in `CONTEXT_INDEX.md`.

**Token estimate saved per agent session:** ~15,000-25,000 tokens that would have been spent on raw log reprocessing.

---

## Summary of Key Principles

| Principle | Why |
|-----------|-----|
| Room is the unit of BIM | All disciplines trace to rooms — traceability, debuggability, BOQ granularity |
| Discipline runtime tables are separate | No data pollution — typed columns per domain |
| Specs are versioned | Single source of truth — never chat messages |
| Design runs are immutable | Audit trail, export stability, legal defense |
| BOQ prices are snapshotted | No retroactive price changes to completed projects |
| Formulas live in code | Testable, debuggable, version-controlled |
| Catalog is JSONB | Flexible, extensible, no schema per component type |
| Audit is append-only | Immutable evidence for legal and compliance |
| Three schema namespaces | Clear ownership, permission control, no naming conflicts |

---

## Related

- [BIM_DB_RECONCILED.md](BIM_DB_RECONCILED.md) — Canonical schema direction
- [ADR Index](../adr/) — All architecture decisions
- [CONTEXT_INDEX.md](../CONTEXT_INDEX.md) — Agent loading guide

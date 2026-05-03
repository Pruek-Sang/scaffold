---
title: "ADR-003: Discipline-Separated Runtime Tables"
status: accepted
date: 2026-05-02
tags: [adr, schema, discipline, runtime, data-pollution]
---

# ADR-003: Discipline-Separated Runtime Tables

## Status

Accepted

## Context

Early BIM DB design (BIM_DB_DESIGN.md) used a single `loads` table with a `discipline` discriminator column. The raw ideation log identified this as a **data pollution** risk: electrical loads, sanitary pipes, structural elements, and solar components have fundamentally different shapes, validation rules, and lifecycle patterns. Mixing them in one table leads to:

- Impossible NOT NULL constraints (fields that are required for one discipline are meaningless for another).
- Complex partial-index queries that are error-prone.
- Weak type safety at the ORM level.
- Difficult BOQ trace and AutoCAD export mapping.

## Decision

**Separate discipline runtime tables**, each with a focused schema for its domain:

- `electrical_loads`
- `electrical_circuits` + `electrical_circuit_loads`
- `plumbing_fixtures`
- `plumbing_segments`
- `structural_elements`
- `solar_components`

Shared cross-cutting columns (e.g., `project_id`, `room_id`, `created_at`) are present in each table. Discipline-specific columns are named and typed per domain, not stuffed into JSONB.

## Consequences

### Positive

- Clear column semantics per discipline — no nullable fields for unrelated disciplines.
- ORM models map 1:1 to domain concepts — cleaner code.
- BOQ trace and drawing object mapping use `source_table` + `source_id` to point to the exact discipline row.
- Validation rules can target specific tables without type filtering.
- Engineers inspecting data see only relevant columns.

### Negative

- More tables to manage (6 runtime + 3 junction vs. 1 generic).
- Querying across disciplines requires UNION or separate queries (rarely needed — results are aggregated higher up).

### Neutral

- `catalog_entries` remains polymorphic (JSONB) — catalog is reference data, not runtime. This separation is intentional.

## Implementation Notes

- Each runtime table has `project_id` and `room_id` for direct traceability.
- `design_run_id` on circuit/segment/element/component tables ties runtime data to the run that produced it.
- `source` column (TEXT: 'user_input', 'template', 'calculated', 'imported') tracks provenance per row.
- See BIM_DB_RECONCILED.md for full column groups per table.

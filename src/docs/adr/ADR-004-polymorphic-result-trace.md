---
title: "ADR-004: Polymorphic Result Trace — calc_results with discipline + source_table + source_id"
status: accepted
date: 2026-05-02
tags: [adr, results, traceability, polymorphic]
---

# ADR-004: Polymorphic Result Trace — `calc_results` with Discipline + Source Table + Source ID

## Status

Accepted

## Context

Calculation results come from multiple disciplines (electrical, sanitary, civil, solar), each with different source tables. A beam calculation result and a wire sizing result have different inputs, outputs, and warnings. We need a unified `calc_results` table that:

- Can store any calculation result regardless of discipline.
- Can trace back to the exact source row (the specific electrical load, structural element, etc.).
- Supports audit, replay, and BOQ quantity trace.

The alternative — one result table per discipline — would proliferate tables (6+ more) and make cross-discipline queries (e.g., "all results for room X") require UNIONs.

## Decision

Use a single `calc_results` table with:

- `discipline` — which domain produced the result
- `calculator_name` — which formula/calculator module ran
- `source_table` + `source_id` — polymorphic FK to the originating runtime row
- `input_data` JSONB — snapshot of calculator inputs
- `output_data` JSONB — structured output (value, breakdown, warnings)
- `room_id`, `floor_id` — optional spatial scoping

This is the **only** table in the schema where the source of truth crosses disciplines. All runtime *inputs* remain discipline-separated (ADR-003). Only *results* converge here.

## Consequences

### Positive

- Single query for "all results of a design run" regardless of discipline.
- BOQ quantity traces can reference `calc_results` rows via `source_table='calc_results'` + `source_id`.
- Audit can replay any calculation by reading `input_data` snapshot.
- Adding a new discipline requires no schema change to `calc_results`.

### Negative

- No foreign key constraint to source rows — referential integrity relies on application logic.
- JSONB input/output snapshots duplicate data already in runtime tables (acceptable for audit immutability).
- Queries filtering by discipline-specific output fields use JSONB path operators (slower but acceptable at MVP scale).

### Neutral

- `validation_results` uses the same pattern: `source_table` + `source_id` for traceability.
- `boq_items` and `drawing_objects` also use this polymorphic trace pattern for source mapping.

## `source_table` / `source_id` Validation Strategy

### Problem

`source_table` is a free-form `TEXT` column with no foreign key constraint. A typo like `'electrical_lods'` instead of `'electrical_loads'` produces orphaned traces that are hard to debug. The same applies to `source_id` — without a FK, it can reference a non-existent row.

### Decision: Allow-List + Dual Validation

1. **Application-layer allow-list:** A centrally defined set of valid `source_table` values maintained in a Python enum or constant module. Every write to `calc_results` validates `source_table` against this allow-list before INSERT. Invalid values raise a clear error.

2. **Database-level constraint (conceptual, SQL deferred to discussion):** A CHECK constraint or a dedicated `source_tables` lookup table that constrains `source_table` to known values. The exact mechanism (CHECK with array literal vs. small reference table) will be finalized during the SQL discussion.

3. **Source ID format:** All `source_id` values are valid UUIDs referencing rows in the corresponding table. Application-layer validation confirms the referenced row exists before INSERT. A DB-level FK is impractical here because `source_id` could point to any of 15+ tables, but a NOT NULL + valid-UUID CHECK is possible.

### Consequences

- **Positive:** Catch typo bugs at write time rather than discovering them when traces fail.
- **Positive:** Both app-layer and DB-layer constraints mean defense in depth.
- **Negative:** Adding a new discipline requires updating both the allow-list and potentially the DB constraint.
- **Neutral:** The allow-list pattern is the same one used for `boq_items.source_table` and `drawing_objects.source_table` — consistent across the schema.

### SQL to Be Finalized

The exact SQL for the allow-list mechanism (CHECK constraint vs. reference table) is **deferred to the SQL discussion**. The concept is agreed; the implementation detail is a Phase B task.

## Implementation Notes

```sql
calc_results (
    id UUID PK,
    design_run_id UUID FK,
    project_id UUID FK,
    discipline TEXT NOT NULL,
    calculator_name TEXT NOT NULL,
    source_table TEXT,        -- 'electrical_loads', 'structural_elements', etc.
    source_id UUID,
    room_id UUID,
    floor_id UUID,           -- nullable
    input_data JSONB,
    output_data JSONB,
    warnings JSONB,
    duration_ms INT,
    created_at TIMESTAMPTZ
);
```

Index on `(design_run_id, discipline)` and `(source_table, source_id)` for fast trace-back.

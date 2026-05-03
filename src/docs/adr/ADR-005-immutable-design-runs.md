---
title: "ADR-005: Immutable Design Runs"
status: accepted
date: 2026-05-02
tags: [adr, design-run, immutability, versioning]
---

# ADR-005: Immutable Design Runs

## Status

Accepted

## Context

Each time a user clicks "Calculate" (or when a design run is triggered), the system must produce a set of results that can be trusted for audit, comparison, and legal liability. If results are mutable (can be overwritten or updated in place), the following problems arise:

- Old project exports reference results that no longer exist in the DB.
- Two users cannot trust they are looking at the same calculation.
- Audit cannot determine what the system actually computed at a given point in time.
- Legal defense is undermined because output cannot be proven immutable.

## Decision

Every calculation creates a new `design_runs` row. Results, BOQ items, drawing objects, validation results, and exports are all children of exactly one design run. **No design run is ever modified after creation.**

- Status transitions: `queued → running → completed | failed`
- A `failed` run is final — results are not written.
- A `completed` run is immutable — no UPDATE to its result rows.

## Consequences

### Positive

- All results are auditable — point-in-time truth is preserved.
- Comparing two design runs is a simple query: `SELECT FROM design_runs WHERE id IN (:run_a, :run_b)`.
- BOQ snapshots are automatically versioned — a new run means fresh snapshots.
- Clear legal trail: disclaimer acceptance → design run → exports.

### Negative

- Storage grows with each design run (acceptable — results per run are ~100 rows at MVP scale).
- No "recalculate in place" for quick iterations — user must explicitly create a new run.
- UI must handle multiple design runs per project — show latest by default, allow comparison.

### Neutral

- `input_snapshot` JSONB on `design_runs` captures the spec + standard profile + price book at run time, making the run fully reproducible even if reference data changes later.
- `result_summary` JSONB on `design_runs` caches total/demand values for fast dashboard loading without querying child tables.

## Implementation Notes

```sql
design_runs (
    id UUID PK,
    project_id UUID FK,
    spec_id UUID FK,
    spec_version INT,
    standard_profile_id UUID,
    price_book_id UUID,
    status TEXT,              -- 'queued', 'running', 'completed', 'failed'
    input_snapshot JSONB,    -- frozen spec + profile + price book references
    result_summary JSONB,    -- cached totals for dashboard
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_by UUID,
    created_at TIMESTAMPTZ
);
```

- Child tables (`calc_results`, `boq_items`, `drawing_objects`, `validation_results`, `exports`) all reference `design_run_id`.
- DB function `create_design_run()` to set status + input_snapshot atomically.
- DB function `finalize_design_run()` to set status + finished_at + result_summary.

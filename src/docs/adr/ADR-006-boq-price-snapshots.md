---
title: "ADR-006: BOQ Price Snapshots"
status: accepted
date: 2026-05-02
tags: [adr, boq, price, snapshot, versioning]
---

# ADR-006: BOQ Price Snapshots

## Status

Accepted

## Context

BOQ items reference catalog entries and price book entries. If the price book is updated (new quarter, supplier change, inflation adjustment), existing project BOQs would change retroactively if they only store FK references. This is unacceptable for:

- Contractor bidding — the price used at bid time must be preserved.
- Project audit — later review must see the same numbers the client saw.
- Legal defense — price disputes require point-in-time evidence.

## Decision

Each `boq_items` row captures a **price snapshot** at design run time:

- `unit_price_thb` — the price used at calculation time (scalar, not FK).
- `price_snapshot` JSONB — full frozen record: `{catalog_code, price_book, price_book_version, source, locked_at, unit_price_thb}`.

The FK to `price_book_items` is preserved for analytical queries ("what price book was used?"), but the authoritative unit price is the snapshot, not the FK.

## Consequences

### Positive

- BOQs are immutable once the design run is finalized — prices never drift.
- Audit can always see the exact price used at calculation time.
- Price book updates do not affect completed projects.
- Contractors and clients receive consistent numbers.

### Negative

- Slightly more data per BOQ row (the price_snapshot JSONB — ~200 bytes per row, acceptable).
- Application code must explicitly snapshot prices during BOQ assembly — cannot be lazy-loaded from FK.

### Neutral

- Price book entries themselves (`price_book_items`) are versioned per effective date range, using `is_active` soft deactivation (no hard delete).
- BOQ quantity traces (`quantity_traces` table) reference the design run's calc_results for source quantities.

## Implementation Notes

```sql
boq_items (
    id UUID PK,
    design_run_id UUID FK,
    project_id UUID FK,
    catalog_entry_id UUID FK,     -- informational FK
    price_book_id UUID FK,         -- informational FK
    discipline TEXT,
    section TEXT,
    description TEXT,
    quantity FLOAT,
    unit TEXT,
    unit_price_thb FLOAT,           -- SNAPSHOTTED — authoritative
    total_price_thb FLOAT,
    source_table TEXT,
    source_id UUID,
    source_ref TEXT,
    price_snapshot JSONB,           -- frozen {catalog_code, price_book, version, source, locked_at}
    created_at TIMESTAMPTZ
);
```

- DB function `snapshot_boq_price()` to populate `unit_price_thb` + `price_snapshot` from current `price_book_items` at run time.
- WARNING: do NOT update `unit_price_thb` after run finalization — it is immutable per ADR-005.

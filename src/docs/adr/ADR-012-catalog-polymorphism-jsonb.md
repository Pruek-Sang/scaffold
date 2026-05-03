---
title: "ADR-012: Catalog Polymorphism via JSONB"
status: accepted
date: 2026-05-02
tags: [adr, catalog, jsonb, polymorphism, reference-data]
---

# ADR-012: Catalog Polymorphism via JSONB

## Status

Accepted

## Context

SCAFFOLD's catalog contains reference/master data for all component types used across disciplines: electrical devices (breakers, cables, panels), plumbing fixtures (WCs, lavatories, water heaters), structural materials (rebar sizes, concrete grades), and architectural items (doors, windows, finishes). Each type has different properties:

```text
Breaker: amps, poles, interrupt_rating, curve_type
WC: flush_type, bowl_height, rim_material
Rebar: diameter_mm, grade, yield_strength
Door: width, height, material, fire_rating
```

There are two opposing approaches:

1. **Fully normalized relational** — one table per component type. This is clean and type-safe, but creates 25+ catalog tables, each with 10-50 rows. Schema migrations are needed for every new component property. Queries that need "all catalog items in a price book" require UNIONs across 25 tables.

2. **Single table with generic columns** — `catalog_entries` with `type` discriminator and generic columns (`value_text`, `value_number_1`, etc.). This is the "Entity-Attribute-Value" anti-pattern: columns have no semantic meaning, data integrity cannot be enforced, and queries are painful.

The decision is between these extremes and a hybrid: polymorphic JSONB.

## Decision

Use a single `catalog_entries` table with a `kind` discriminator and a `data` JSONB column for type-specific properties. This is the **only** JSONB-polymorphic table in the schema — all runtime discipline data remains strictly relational.

- `catalog_entries.kind` — enum or TEXT discriminator: `'circuit_breaker'`, `'cable'`, `'wc'`, `'lavatory'`, `'rebar'`, `'door'`, etc.
- `catalog_entries.data` — JSONB with type-specific properties. Shape is validated at the application layer.
- Shared columns (name, description, unit, manufacturer, model) remain as first-class relational columns.

**Runtime data is NOT polymorphic.** Discipline runtime tables (`electrical_loads`, `plumbing_fixtures`, `structural_elements`) are fully relational with typed columns. JSONB is reserved for catalog/reference data only.

## Consequences

### Positive

- Adding a new component type requires no schema migration — just a new `kind` value and application-layer validation.
- Single table for all catalog queries (price book joins, search, filtering by kind).
- Shared columns (name, unit, manufacturer) can have FK constraints and indexes.
- Each row is self-describing via its `kind` discriminator.
- Price books and BOQ items reference `catalog_entries` via a simple FK.

### Negative

- No database-level schema enforcement within the JSONB `data` column — application code must validate shape on write.
- JSONB queries for type-specific fields use path operators (`data->>'amps'`) — slightly slower and less readable than column references.
- ORM models for catalog entries require a generic model with a typed accessor pattern or a union type in Python.

### Neutral

- Maximum catalog size is estimated at 250-500 rows — the JSONB performance trade-off is negligible at this scale.
- The same pattern was used successfully in the ACA Mozart project (polymorphic `catalog_entries` was one of the few well-designed parts of that schema).
- This is a one-time design decision: switching from JSONB to relational later would be a data migration, but is unlikely given the stable scale.

## Implementation Notes

```text
catalog_entries (
    id UUID PK,
    kind TEXT NOT NULL,              -- 'circuit_breaker', 'cable', 'wc', 'door', etc.
    code TEXT UNIQUE,                -- e.g., 'CB-32A-2P', 'WC-WALL-ECO'
    name TEXT NOT NULL,              -- human-readable: "32A 2-Pole Circuit Breaker"
    description TEXT,
    manufacturer TEXT,
    model TEXT,
    unit TEXT NOT NULL,              -- 'ea', 'm', 'kg', 'set'
    data JSONB NOT NULL DEFAULT '{}',-- type-specific properties
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
);
```

- Index: `(kind, code)` for fast lookup by type + code.
- Index: GIN on `data` for JSONB queries if needed (add later when query patterns emerge).
- Application-layer validation: a Python class per `kind` that validates the `data` shape before write (e.g., `CircuitBreakerData.validate()` checks for `amps`, `poles`, `interrupt_rating`).

## SQL Discussion Deferrals

- Exact serialization format for each `kind`'s `data` shape.
- Whether to use a PostgreSQL ENUM for `kind` or a TEXT column with app-layer validation.
- Whether to create a `source_tables` reference table for the allow-list pattern (used by ADR-004's `source_table` validation) that could also constrain `kind` values.

These details are **deferred to the Phase B SQL discussion** — the concept is accepted, the implementation specifics are open.

## Related

- [ADR-003: Discipline-Separated Runtime Tables](../adr/ADR-003-discipline-runtime-tables.md)
- [ADR-004: Polymorphic Result Trace](../adr/ADR-004-polymorphic-result-trace.md)
- [BIM_DB_RATIONALE.md](../reference/BIM_DB_RATIONALE.md) — §4 (Catalog JSONB vs. Runtime Relational)
- [BIM_DB_RECONCILED.md](../reference/BIM_DB_RECONCILED.md) — §F (Catalog / Price / BOQ)

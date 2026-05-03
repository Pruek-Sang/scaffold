---
title: "ADR-011: Room as Primary BIM Unit"
status: accepted
date: 2026-05-02
tags: [adr, bim, room, spatial, architecture]
---

# ADR-011: Room as Primary BIM Unit

## Status

Accepted

## Context

SCAFFOLD must organize building data in a way that supports engineering analysis, BOQ generation, and multi-discipline coordination. There are several possible spatial primitives:

- **Project-level** — all data is flat, scoped only to the project. Simple but loses spatial granularity.
- **Floor-level** — data is grouped by floor but rooms within a floor are indistinguishable.
- **Element-level** — each element (wall, door, pipe) stands alone with no spatial parent. Maximum flexibility but no natural grouping for room-by-room analysis.
- **Room-level** — every discipline runtime row traces back to a specific room. Supports room-by-room calculation, BOQ per room, and cross-discipline coordination within a space.

The ACA Mozart project analysis and BIM domain standards (ISO 19650) both indicate that rooms/spaces are the fundamental unit for MEP engineering: engineers calculate loads per room, size pipes per room, and owners think in rooms.

## Decision

Rooms are the primary BIM unit. All discipline runtime data must trace back to a specific room where applicable.

- `bim.rooms` is the spatial anchor within the `bim` schema.
- Every discipline runtime table (`electrical_loads`, `plumbing_fixtures`, `structural_elements`, `solar_components`) has a `room_id` FK to `bim.rooms`.
- Calculation results in `calc_results` may optionally scope to a `room_id`.
- BOQ quantity traces in `quantity_traces` reference rooms for per-room quantity breakdown.
- Drawing objects in `drawing_objects` identify which room they belong to.
- Architectural elements (`room_elements`) are direct children of rooms.

Exceptions (data that does not trace to a room):
- `floors` — rooms are children of floors, so floors exist as independent entities.
- `projects` — root entity, above floors.
- `design_runs` — scoped to project/spec version, not a single room.
- `catalog_entries`, `price_books`, `price_book_items` — reference data, not spatial.
- `audit_events`, `liability_events` — governance logs, not spatial.

## Consequences

### Positive

- Natural granularity for engineering calculations: loads per room, fixtures per room, structural elements per room.
- BOQ can be produced per room or aggregated — both are trivial queries.
- Cross-discipline coordination within a room is straightforward (all data for room_id = X).
- Owners think in rooms ("living room", "master bedroom") — aligns with the Brief Mode UX.

### Negative

- Space-less elements (corridor walls, roof beams, site utilities) need an implicit or null room. Policy: use a default "common" or "site" room per floor for non-room elements. The `room_id` column is nullable to accommodate this.
- Some discipline data (e.g., main electrical panel, water meter) is building-level, not room-level. These are stored with `room_id = NULL` or linked to a "building-level" pseudo-room.
- Query patterns must always check for `room_id IS NOT NULL` when doing room-based aggregation.

### Neutral

- Floor hierarchy is preserved: `floors -> rooms -> room_elements` and `floors -> rooms -> discipline_data`.
- A `floor_id` column is also present on discipline tables for direct floor-scoped queries (denormalized for performance — the canonical parent is `room_id`).

## Implementation Notes

- `bim.rooms` table: `id`, `project_id`, `floor_id`, `name`, `room_type` (enum: bedroom, living, kitchen, bathroom, corridor, utility, other), `area_sqm`, `level`, `sort_order`, `created_at`, `updated_at`.
- All discipline runtime tables reference `rooms.id` via FK with `ON DELETE RESTRICT` (prevents deleting a room that has dependent data).
- The nullable `room_id` pattern: `room_id UUID REFERENCES bim.rooms(id) ON DELETE RESTRICT` (nullable for non-room data).
- BOQ aggregation: `SELECT r.name, SUM(qt.quantity) FROM quantity_traces qt JOIN bim.rooms r ON r.id = qt.room_id GROUP BY r.name;`

## Related

- [ADR-003: Discipline-Separated Runtime Tables](../adr/ADR-003-discipline-runtime-tables.md)
- [BIM_DB_RECONCILED.md](../reference/BIM_DB_RECONCILED.md) — Schema direction with room-first architecture

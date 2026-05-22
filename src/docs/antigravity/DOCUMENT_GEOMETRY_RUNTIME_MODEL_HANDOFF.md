# SCAFFOLD BIM Geometry Runtime Model v1 — Design Handoff

> **Author:** Antigravity Design Agent  
> **Date:** 2026-05-23  
> **Status:** REVIEWED DRAFT — Codex review patch applied; ready for Cipher implementation planning  
> **Migration:** `020_bim_geometry_runtime`  
> **Schema:** `bim` (existing PostgreSQL schema)

---

## 1. Problem Statement

### Current State

SCAFFOLD's BIM data model has:

| Layer | Tables | What It Stores |
|-------|--------|----------------|
| **Reference catalog** | `catalog_entries`, `price_book_items` | Global product/material types, prices |
| **Project structure** | `projects`, `floors`, `rooms` | Hierarchy: project → floor → room |
| **Room elements** | `room_elements` | `element_type`, `catalog_ref`, `quantity` — **no geometry** |
| **Discipline runtime** | `electrical_loads`, `plumbing_fixtures`, `structural_elements`, etc. | Quantities per room — **no placement coordinates** |
| **Drawing output** | `drawing_objects` | Generated 2D geometry per design run — **output only, not source of truth** |

### What Is Missing

There is **no persisted spatial/geometric source-of-truth** between "room has 4 walls" and "here's the DXF output." Specifically:

1. **Room boundary vertices** — ordered polygon defining room shape
2. **Wall segments** — individual wall runs with thickness, material type, start/end coordinates
3. **Openings** — doors and windows placed in specific wall segments with position/dimensions
4. **Device placements** — electrical outlets, switches, lights placed at specific (x, y, z) in rooms
5. **Plumbing fixture placements** — fixtures placed at specific coordinates
6. **Pipe routes** — pipe segments with 3D routing
7. **Roof planes** — slope, ridge, eave/elevation metadata
8. **Roof plane boundary vertices** — ordered polygon vertices per roof plane
9. **Site boundary** — property line polygon
10. **Structural grids** — column grid lines
11. **Columns** — placed on grid intersections
12. **Footings** — foundation elements under columns/walls

Without these, the following document generators **cannot produce honest output**:

| Document | Missing Data |
|----------|-------------|
| A1 Floor Plan | Wall segments, openings, room boundaries |
| A3 Door Schedule | Opening dimensions, wall host, hardware spec |
| A4 Window Schedule | Opening dimensions, wall host, glass spec |
| A6 Section | Wall segments with heights, floor elevations, roof planes |
| A7 Roof Plan | Roof planes, ridges, eaves, slopes |
| E3 Lighting RCP | Device placements (ceiling), circuit assignments |
| E4 Receptacle Plan | Device placements (wall), circuit assignments |
| C4 Foundation Plan | Footings, structural grids, columns |
| X3 Site Plan | Site boundary, building footprint, setbacks |

---

## 2. Design Principles

1. **Runtime geometry is relational-first.** Core coordinates stored as typed Numeric columns, not JSONB blobs.
2. **Catalog stays reference-only.** `catalog_entries` stores type/material/pricing data. Runtime geometry tables store project-specific spatial instances.
3. **Every runtime row has lineage.** Standard provenance columns: `project_id`, `floor_id` (where relevant), `room_id` (where relevant), `source_spec_id`, `design_run_id`, `status`, `source`, `confidence`.
4. **DrawingObject remains output-only.** Runtime geometry tables are the source of truth. DrawingObjects are generated _from_ them during export.
5. **JSONB is allowed only for non-core metadata** (e.g., `properties` bag, `style_overrides`, `annotations`) — never for coordinates or dimensional data.
6. **Follows existing SCAFFOLD conventions:** `bim` schema, UUIDMixin + TimestampMixin, ON DELETE CASCADE for parent-child, ON DELETE SET NULL for optional references, ON DELETE RESTRICT for audit-critical references.

---

## 3. Key Design Decisions

### Decision 1: Should openings link to one wall_segment or also room_from/room_to?

**Answer: Both.**

An opening has:
- `wall_segment_id` (FK, NOT NULL) — the wall it is cut into
- `room_id` (FK, NOT NULL) — the room that "owns" this opening for BIM hierarchy purposes
- `connects_to_room_id` (FK, nullable) — the room on the other side (NULL for exterior openings)

**Rationale:** Door/window schedules need the wall host. Floor plans need to know which rooms an opening connects. Exterior windows/doors have no `connects_to_room_id`.

### Decision 2: Should wall_segments be per room or shared across adjacent rooms?

**Answer: Per room with adjacency link.**

Each wall segment belongs to exactly one room (`room_id` FK NOT NULL). When two rooms share a wall, two wall_segment rows exist — one per room — linked by a nullable `adjacent_wall_segment_id`.

**Rationale:**
- Simplifies ownership and CASCADE delete (deleting a room deletes its walls).
- Each room can specify different finishes on its side of a shared wall.
- Adjacent link enables thickness validation (shared walls should have matching extents).
- Alternative (single shared wall with junction table) is more complex and harder to cascade.

### Decision 3: Should room_boundary_vertices be canonical, or derived from wall_segments?

**Answer: room_boundary_vertices are canonical (authoritative).**

Wall segments are generated FROM room boundary vertices during brief materialization. The room boundary polygon is the simpler, more fundamental representation. Wall segments add thickness and material.

**Flow:**
```
Brief → Room (width_m, length_m) → room_boundary_vertices (polygon) → wall_segments (with thickness)
```

**Rationale:**
- User's brief specifies room dimensions, not wall centerlines.
- Rectangular rooms trivially produce 4 boundary vertices from width/length.
- Custom polygonal rooms (L-shapes, etc.) are specified as vertex lists.
- Wall segments are derived by offsetting boundary vertices inward by half-wall-thickness.

### Decision 4: Should DrawingObject remain generated output only, not source of truth?

**Answer: Yes. DrawingObject is STRICTLY output.**

Runtime geometry tables (wall_segments, openings, etc.) are the source of truth. DrawingObjects are produced by document generators reading from runtime tables. DrawingObjects reference their source via `source_table`/`source_id` polymorphic columns (already in the current schema).

### Decision 5: Minimum data needed per document

| Document | Required Runtime Tables | Minimum Fields |
|----------|------------------------|----------------|
| **A1 Floor Plan** | `room_boundary_vertices`, `wall_segments`, `openings` | Boundary polygon, wall thickness, opening positions/widths |
| **A3 Door Schedule** | `openings` (where `opening_type = 'door'`), `wall_segments` | Width, height, wall host, swing direction, hardware, catalog_ref |
| **A4 Window Schedule** | `openings` (where `opening_type = 'window'`), `wall_segments` | Width, height, sill height, wall host, glass type, catalog_ref |
| **A6 Section** | `wall_segments`, `openings`, `roof_planes`, floors with `elevation_m` | Wall heights, floor elevations, roof slope, opening positions in section cut |
| **A7 Roof Plan** | `roof_planes` | Slope, ridge lines, eave lines, overhang |
| **E3 Lighting RCP** | `electrical_device_placements` (ceiling-mounted), `electrical_circuits` | Device type, (x,y) position, circuit assignment |
| **E4 Receptacle Plan** | `electrical_device_placements` (wall-mounted), `electrical_circuits` | Device type, wall_segment host, position along wall, mounting height |
| **C4 Foundation Plan** | `structural_grids`, `columns`, `footings` | Grid lines, column positions, footing dimensions |
| **X3 Site Plan** | `site_boundary_vertices`, `room_boundary_vertices` (building footprint) | Property polygon, building footprint polygon, setback distances |

---

## 4. Runtime Geometry Tables — Detailed Schema

All tables are in the `bim` schema. All use `UUIDMixin` (UUID PK with `gen_random_uuid()`) and `TimestampMixin` (`created_at`, `updated_at`).

### Standard Lineage Columns (present on ALL runtime geometry tables)

```
project_id          UUID NOT NULL FK → bim.projects.id ON DELETE CASCADE
source_spec_id      UUID NULL     FK → bim.project_specs.id ON DELETE SET NULL
design_run_id       UUID NULL     (plain UUID, no FK until Phase 5 matures)
status              VARCHAR(20) NOT NULL DEFAULT 'preliminary'
                    -- Values: 'preliminary', 'confirmed', 'locked', 'superseded'
source              VARCHAR(20) NOT NULL DEFAULT 'ai'
                    -- Values: 'ai', 'user', 'import', 'default'
confidence          NUMERIC(3,2) NULL
                    -- 0.00–1.00, NULL = not assessed
```

---

### 4.1 `room_boundary_vertices`

**Purpose:** Ordered polygon vertices defining the 2D boundary of a room on its floor plane.

**Why it exists:** Room currently has `width_m` and `length_m` but no polygon. For non-rectangular rooms, floor plans, area calculations, and wall segment generation all need a proper polygon.

**Relationship:** Child of `rooms`. One room → N vertices (ordered by `vertex_order`).

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `room_id` | UUID | NO | — | FK → `bim.rooms.id` ON DELETE CASCADE | Parent room |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Denormalized for query |
| `floor_id` | UUID | NO | — | FK → `bim.floors.id` ON DELETE CASCADE | Denormalized for query |
| `vertex_order` | INTEGER | NO | — | — | 0-based sequential order |
| `x_m` | NUMERIC(10,4) | NO | — | — | X coordinate in meters (floor-local origin) |
| `y_m` | NUMERIC(10,4) | NO | — | — | Y coordinate in meters (floor-local origin) |
| `is_arc_midpoint` | BOOLEAN | NO | `false` | — | If true, this vertex is the midpoint of an arc between prev and next |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage (plain UUID) |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Unique Constraint:** `(room_id, vertex_order)` — one vertex per order position per room.

**Indexes:**
- `ix_bim_room_boundary_vertices_room_id` on `room_id`
- `ix_bim_room_boundary_vertices_project_floor` on `(project_id, floor_id)`

**Brief inference:** For rectangular rooms, 4 vertices are auto-generated from `Room.width_m` × `Room.length_m`:
```
(0, 0), (width, 0), (width, length), (0, length)
```

**NEEDS_DATA:** Non-rectangular room shapes require user input or architectural AI inference.

**Unlocks:** A1 Floor Plan, A6 Section (room outlines), X3 Site Plan (building footprint), area validation.

---

### 4.2 `wall_segments`

**Purpose:** Individual wall runs within a room. Each segment is a linear element with start/end coordinates, thickness, height, and material type.

**Why it exists:** RoomElement records `element_type = 'wall'` with quantity but no geometry. Wall segments provide the spatial and dimensional data needed for floor plans, sections, BOQ (wall area calculations), and opening host references.

**Relationship:** Child of `rooms`. One room → N wall segments. Optionally linked to an adjacent wall segment in a neighboring room.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `room_id` | UUID | NO | — | FK → `bim.rooms.id` ON DELETE CASCADE | Parent room |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Denormalized |
| `floor_id` | UUID | NO | — | FK → `bim.floors.id` ON DELETE CASCADE | Denormalized |
| `segment_order` | INTEGER | NO | — | — | Order around room perimeter (0-based) |
| `start_x_m` | NUMERIC(10,4) | NO | — | — | Start point X (floor-local) |
| `start_y_m` | NUMERIC(10,4) | NO | — | — | Start point Y (floor-local) |
| `end_x_m` | NUMERIC(10,4) | NO | — | — | End point X (floor-local) |
| `end_y_m` | NUMERIC(10,4) | NO | — | — | End point Y (floor-local) |
| `thickness_m` | NUMERIC(6,4) | NO | `0.15` | — | Wall thickness in meters |
| `height_m` | NUMERIC(6,2) | NO | `2.80` | — | Wall height in meters |
| `wall_type_code` | VARCHAR(100) | YES | — | — | Reference to catalog: `catalog_entries.code` WHERE `kind = 'wall_type'` |
| `is_exterior` | BOOLEAN | NO | `false` | — | Exterior wall flag |
| `is_structural` | BOOLEAN | NO | `false` | — | Load-bearing flag |
| `adjacent_wall_segment_id` | UUID | YES | — | FK → `bim.wall_segments.id` ON DELETE SET NULL | Shared wall in adjacent room |
| `finish_interior` | VARCHAR(100) | YES | — | — | Interior finish code (e.g., 'paint_white', 'tile_ceramic') |
| `finish_exterior` | VARCHAR(100) | YES | — | — | Exterior finish code (only for exterior walls) |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Unique Constraint:** `(room_id, segment_order)` — one segment per order per room.

**Indexes:**
- `ix_bim_wall_segments_room_id` on `room_id`
- `ix_bim_wall_segments_project_floor` on `(project_id, floor_id)`
- `ix_bim_wall_segments_adjacent` on `adjacent_wall_segment_id`

**Brief inference:**
- Rectangular room → 4 wall segments derived from boundary vertices.
- Default `thickness_m = 0.15` (Thai standard: 15 cm masonry wall).
- Default `height_m = 2.80` (Thai standard: floor-to-ceiling for residential).
- `is_exterior` inferred from room position in floor layout (NEEDS_DATA for multi-room layouts).

**NEEDS_DATA:**
- Wall material type (unless brief specifies)
- Structural vs. partition distinction
- Finishes

**Unlocks:** A1 Floor Plan, A3 Door Schedule (wall host), A4 Window Schedule (wall host), A6 Section, BOQ wall quantities.

---

### 4.3 `openings`

**Purpose:** Doors and windows placed in specific wall segments. Each opening has dimensions, position along the wall, and type classification.

**Why it exists:** RoomElement records doors/windows as `element_type + quantity` with no placement. Document generators need exact position, dimensions, and host wall to produce floor plans, schedules, and sections.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `wall_segment_id` | UUID | NO | — | FK → `bim.wall_segments.id` ON DELETE CASCADE | Host wall |
| `room_id` | UUID | NO | — | FK → `bim.rooms.id` ON DELETE CASCADE | Owning room |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Denormalized |
| `floor_id` | UUID | NO | — | FK → `bim.floors.id` ON DELETE CASCADE | Denormalized |
| `opening_type` | VARCHAR(20) | NO | — | CHECK (`opening_type IN ('door', 'window', 'opening')`) | Classification |
| `opening_subtype` | VARCHAR(50) | YES | — | — | e.g., 'sliding', 'casement', 'hinged', 'fixed', 'folding' |
| `width_m` | NUMERIC(6,3) | NO | — | — | Opening width |
| `height_m` | NUMERIC(6,3) | NO | — | — | Opening height |
| `sill_height_m` | NUMERIC(6,3) | YES | `0.00` | — | Distance from floor to bottom of opening (0 for doors) |
| `position_along_wall_m` | NUMERIC(10,4) | NO | — | — | Distance from wall segment start to opening center |
| `swing_direction` | VARCHAR(20) | YES | — | — | 'left', 'right', 'double', 'sliding', NULL for windows |
| `swing_side` | VARCHAR(10) | YES | — | — | 'interior', 'exterior', NULL |
| `catalog_ref` | VARCHAR(100) | YES | — | — | Reference to catalog_entries.code (door_type/window_type) |
| `connects_to_room_id` | UUID | YES | — | FK → `bim.rooms.id` ON DELETE SET NULL | Room on other side (NULL for exterior) |
| `fire_rating` | VARCHAR(20) | YES | — | — | e.g., 'none', '30min', '60min', '90min' |
| `hardware_set` | VARCHAR(100) | YES | — | — | Hardware spec reference |
| `glass_type` | VARCHAR(50) | YES | — | — | For windows: 'clear_6mm', 'tempered_8mm', 'laminated', etc. |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata (color, brand, notes) |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Indexes:**
- `ix_bim_openings_wall_segment_id` on `wall_segment_id`
- `ix_bim_openings_room_id` on `room_id`
- `ix_bim_openings_project_floor` on `(project_id, floor_id)`
- `ix_bim_openings_type` on `opening_type`

**Brief inference:**
- From RoomElement `element_type = 'door'/'window'`, `quantity`, `catalog_ref`.
- Default door: 0.90m × 2.10m, sill = 0.00m.
- Default window: 1.20m × 1.20m, sill = 0.90m.
- Position along wall is evenly distributed if multiple openings (PRELIMINARY).
- `swing_direction` defaults to 'right' for single doors.

**NEEDS_DATA:**
- Exact position along wall
- Glass type for windows
- Fire rating
- Hardware set
- `connects_to_room_id` (requires floor layout topology)

**Unlocks:** A1 Floor Plan (door/window symbols), A3 Door Schedule, A4 Window Schedule, A6 Section.

---

### 4.4 `electrical_device_placements`

**Purpose:** Physical placement of electrical devices (outlets, switches, lights, sensors) at specific coordinates within a room.

**Why it exists:** `electrical_loads` stores aggregated loads per room with no spatial position. Device placements provide the coordinates needed for RCP (reflected ceiling plans) and receptacle plans.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `room_id` | UUID | NO | — | FK → `bim.rooms.id` ON DELETE CASCADE | Parent room |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Denormalized |
| `floor_id` | UUID | NO | — | FK → `bim.floors.id` ON DELETE CASCADE | Denormalized |
| `electrical_load_id` | UUID | YES | — | FK → `bim.electrical_loads.id` ON DELETE SET NULL | Link to load entry |
| `device_type` | VARCHAR(50) | NO | — | — | e.g., 'outlet_single', 'outlet_double', 'switch_single', 'switch_3way', 'downlight', 'fluorescent', 'ceiling_fan', 'smoke_detector' |
| `mounting` | VARCHAR(20) | NO | — | CHECK (`mounting IN ('wall', 'ceiling', 'floor', 'recessed')`) | Mounting location |
| `x_m` | NUMERIC(10,4) | NO | — | — | X position (floor-local) |
| `y_m` | NUMERIC(10,4) | NO | — | — | Y position (floor-local) |
| `z_m` | NUMERIC(6,3) | YES | — | — | Height above floor (NULL = use standard for mounting type) |
| `host_wall_segment_id` | UUID | YES | — | FK → `bim.wall_segments.id` ON DELETE SET NULL | Wall host (for wall-mounted devices) |
| `position_along_wall_m` | NUMERIC(10,4) | YES | — | — | Position along wall (for wall-mounted) |
| `mounting_height_m` | NUMERIC(6,3) | YES | — | — | Mounting height from floor (wall-mounted: default 0.30m for outlets, 1.20m for switches) |
| `circuit_id` | UUID | YES | — | FK → `bim.electrical_circuits.id` ON DELETE SET NULL | Circuit assignment |
| `catalog_ref` | VARCHAR(100) | YES | — | — | Reference to catalog_entries.code (electrical_device_type) |
| `label` | VARCHAR(50) | YES | — | — | User-visible label (e.g., 'SW-01', 'OUT-03') |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Indexes:**
- `ix_bim_elec_dev_placements_room_id` on `room_id`
- `ix_bim_elec_dev_placements_project_floor` on `(project_id, floor_id)`
- `ix_bim_elec_dev_placements_circuit_id` on `circuit_id`
- `ix_bim_elec_dev_placements_mounting` on `mounting`

**Brief inference:**
- From `electrical_loads`: expand each load into N device placements based on quantity.
- Thai residential defaults: outlet height 0.30m, switch height 1.20m, ceiling light at room centroid.
- Wall-mounted devices placed on nearest wall segment (NEEDS_DATA for exact position).

**Unlocks:** E3 Lighting RCP (ceiling-mounted), E4 Receptacle Plan (wall-mounted).

---

### 4.5 `plumbing_fixture_placements`

**Purpose:** Physical placement of plumbing fixtures at specific coordinates within a room.

**Why it exists:** `plumbing_fixtures` stores fixture types and quantities per room with no coordinates. Placements provide spatial data for plumbing plans and section drawings.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `room_id` | UUID | NO | — | FK → `bim.rooms.id` ON DELETE CASCADE | Parent room |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Denormalized |
| `floor_id` | UUID | NO | — | FK → `bim.floors.id` ON DELETE CASCADE | Denormalized |
| `plumbing_fixture_id` | UUID | YES | — | FK → `bim.plumbing_fixtures.id` ON DELETE SET NULL | Link to fixture entry |
| `fixture_type` | VARCHAR(50) | NO | — | — | e.g., 'toilet', 'sink', 'shower', 'bathtub', 'floor_drain', 'washing_machine_outlet', 'water_heater' |
| `x_m` | NUMERIC(10,4) | NO | — | — | X position (floor-local) |
| `y_m` | NUMERIC(10,4) | NO | — | — | Y position (floor-local) |
| `rotation_deg` | NUMERIC(5,1) | NO | `0.0` | — | Rotation in degrees (0 = facing +Y) |
| `host_wall_segment_id` | UUID | YES | — | FK → `bim.wall_segments.id` ON DELETE SET NULL | Wall host (for wall-mounted fixtures) |
| `catalog_ref` | VARCHAR(100) | YES | — | — | Reference to catalog_entries.code |
| `supply_type` | VARCHAR(20) | YES | — | — | 'hot', 'cold', 'hot_cold', NULL |
| `drain_size_mm` | INTEGER | YES | — | — | Drain pipe diameter |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Indexes:**
- `ix_bim_plumb_fix_placements_room_id` on `room_id`
- `ix_bim_plumb_fix_placements_project_floor` on `(project_id, floor_id)`

**Brief inference:**
- From `plumbing_fixtures`: expand each fixture into N placements based on quantity.
- Toilets placed against a wall. Sinks against a wall near water supply.
- Default drain sizes: toilet 100mm, sink 50mm, shower 50mm, floor drain 50mm.
- Positions require room layout knowledge (NEEDS_DATA for exact placement).

**Unlocks:** Plumbing plan, BOQ plumbing quantities, fixture coordination checks.

---

### 4.6 `pipe_routes`

**Purpose:** Pipe routing segments for supply and drainage networks.

**Why it exists:** `plumbing_segments` stores pipe metadata (material, diameter, length) per room but lacks 3D routing coordinates. Pipe routes provide the spatial graph needed for isometric drawings and clash detection.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Denormalized |
| `floor_id` | UUID | NO | — | FK → `bim.floors.id` ON DELETE CASCADE | Denormalized |
| `room_id` | UUID | YES | — | FK → `bim.rooms.id` ON DELETE SET NULL | NULL for runs outside rooms (risers, mains) |
| `plumbing_segment_id` | UUID | YES | — | FK → `bim.plumbing_segments.id` ON DELETE SET NULL | Link to existing segment |
| `route_type` | VARCHAR(30) | NO | — | CHECK (`route_type IN ('supply_cold', 'supply_hot', 'drainage', 'vent', 'rainwater')`) | Pipe system classification |
| `start_x_m` | NUMERIC(10,4) | NO | — | — | Segment start X |
| `start_y_m` | NUMERIC(10,4) | NO | — | — | Segment start Y |
| `start_z_m` | NUMERIC(6,3) | NO | — | — | Segment start Z (elevation) |
| `end_x_m` | NUMERIC(10,4) | NO | — | — | Segment end X |
| `end_y_m` | NUMERIC(10,4) | NO | — | — | Segment end Y |
| `end_z_m` | NUMERIC(6,3) | NO | — | — | Segment end Z (elevation) |
| `diameter_mm` | NUMERIC(6,2) | NO | — | — | Pipe diameter |
| `material` | VARCHAR(50) | NO | — | — | Pipe material (e.g., 'PVC', 'PPR', 'copper', 'galvanized') |
| `slope_percent` | NUMERIC(5,2) | YES | — | — | For drainage: slope in percent (e.g., 1.00 = 1%) |
| `catalog_ref` | VARCHAR(100) | YES | — | — | Reference to catalog_entries.code |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata (fittings, insulation) |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Indexes:**
- `ix_bim_pipe_routes_project_floor` on `(project_id, floor_id)`
- `ix_bim_pipe_routes_room_id` on `room_id`
- `ix_bim_pipe_routes_route_type` on `route_type`

**Brief inference:**
- Minimal. Pipe routing requires engineering calculation.
- Drain slopes can be defaulted (1% for horizontal drainage per Thai standards).
- Most routing data is NEEDS_DATA.

**Unlocks:** Plumbing plan, isometric drawings, clash detection, BOQ pipe quantities.

---

### 4.7 `roof_planes`

**Purpose:** Individual roof surfaces (planes) defined by slope, orientation, and boundary.

**Why it exists:** No roof geometry exists in the current model. A7 Roof Plan and A6 Section require roof shape data.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Parent project |
| `floor_id` | UUID | YES | — | FK → `bim.floors.id` ON DELETE SET NULL | Top floor (if applicable) |
| `roof_type_code` | VARCHAR(100) | YES | — | — | Reference to catalog: `catalog_entries.code` WHERE `kind = 'roof_type'` |
| `plane_label` | VARCHAR(50) | NO | — | — | e.g., 'R1', 'R2', 'R3' |
| `slope_deg` | NUMERIC(5,2) | NO | — | — | Slope angle in degrees |
| `slope_direction_deg` | NUMERIC(5,1) | NO | — | — | Compass direction the slope faces (0=N, 90=E, 180=S, 270=W) |
| `ridge_elevation_m` | NUMERIC(6,3) | NO | — | — | Ridge height above datum |
| `eave_elevation_m` | NUMERIC(6,3) | NO | — | — | Eave height above datum |
| `overhang_m` | NUMERIC(4,3) | NO | `0.60` | — | Eave overhang distance |
| `material` | VARCHAR(50) | YES | — | — | Roof material (e.g., 'metal_sheet', 'concrete_tile', 'clay_tile', 'flat_concrete') |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata (color, insulation, gutter spec) |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Boundary storage:** Roof plane boundaries are core drawing geometry and must be relational. Store ordered vertices in `roof_plane_boundary_vertices`, not JSONB.

**Indexes:**
- `ix_bim_roof_planes_project_id` on `project_id`

### 4.8 `roof_plane_boundary_vertices`

**Purpose:** Ordered plan-view polygon vertices for each `roof_planes` row.

**Why it exists:** A7 roof plans need parseable roof boundaries. Keeping vertices relational preserves the project rule that core BIM geometry is not stored as JSONB.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `roof_plane_id` | UUID | NO | — | FK → `bim.roof_planes.id` ON DELETE CASCADE | Parent roof plane |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Query scoping |
| `vertex_order` | INTEGER | NO | — | UNIQUE(`roof_plane_id`, `vertex_order`) | Ordered polygon sequence |
| `x_m` | NUMERIC(10,4) | NO | — | — | Plan coordinate |
| `y_m` | NUMERIC(10,4) | NO | — | — | Plan coordinate |
| `z_m` | NUMERIC(10,4) | YES | — | — | Optional elevation point |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | Timestamp |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | Timestamp |

**Indexes:**
- `ix_bim_roof_plane_boundary_vertices_plane_id` on `roof_plane_id`
- `ix_bim_roof_plane_boundary_vertices_project_id` on `project_id`

**Brief inference:**
- From brief: roof type (gable, hip, flat) → infer number of planes and slopes.
- Default gable: 2 planes at 25° slope (Thai standard for residential).
- Default hip: 4 planes.
- Ridge/eave elevations derived from floor count × floor height + wall height.

**NEEDS_DATA:**
- Roof material
- Overhang specifics
- Complex roof shapes

**Unlocks:** A7 Roof Plan, A6 Section (roof profile), structural load calculations.

---

### 4.9 `site_boundary_vertices`

**Purpose:** Ordered polygon vertices defining the property/site boundary.

**Why it exists:** No site geometry exists. X3 Site Plan requires property boundary, building footprint position, and setback validation.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Parent project |
| `vertex_order` | INTEGER | NO | — | — | 0-based sequential order |
| `x_m` | NUMERIC(12,4) | NO | — | — | X coordinate (site-local origin, meters) |
| `y_m` | NUMERIC(12,4) | NO | — | — | Y coordinate (site-local origin, meters) |
| `is_curved` | BOOLEAN | NO | `false` | — | If true, edge from this vertex to next is curved |
| `bearing_deg` | NUMERIC(5,2) | YES | — | — | Survey bearing to next vertex (optional) |
| `distance_to_next_m` | NUMERIC(10,3) | YES | — | — | Survey distance to next vertex (optional) |
| `properties` | JSONB | NO | `'{}'` | — | Adjacency info (neighbor name, road name, etc.) |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Unique Constraint:** `(project_id, vertex_order)` — one vertex per order per project.

**Indexes:**
- `ix_bim_site_boundary_vertices_project_id` on `project_id`

**Brief inference:**
- From brief: site area → assume rectangular with area-matching dimensions (PRELIMINARY).
- Setback distances from Thai building code (พ.ร.บ.ควบคุมอาคาร): front 3m, sides 2m, rear 2m.

**NEEDS_DATA:** Actual site dimensions, orientation, survey data.

**Unlocks:** X3 Site Plan, setback validation, building coverage ratio check.

---

### 4.10 `structural_grids`

**Purpose:** Column grid lines defining the structural layout.

**Why it exists:** No structural grid exists. C4 Foundation Plan and structural drawings require grid lines for column placement and dimensioning.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Parent project |
| `axis_label` | VARCHAR(10) | NO | — | — | Grid label: 'A', 'B', 'C' or '1', '2', '3' |
| `axis_direction` | VARCHAR(1) | NO | — | CHECK (`axis_direction IN ('X', 'Y')`) | Grid line direction |
| `position_m` | NUMERIC(10,4) | NO | — | — | Position along perpendicular axis (meters from origin) |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Unique Constraint:** `(project_id, axis_label, axis_direction)` — one grid line per label-direction per project.

**Indexes:**
- `ix_bim_structural_grids_project_id` on `project_id`

**Brief inference:**
- Grid spacing from building dimensions: typically 3–6m spans for residential.
- X-axis grids labeled 'A', 'B', 'C'; Y-axis grids labeled '1', '2', '3'.
- Number of grids derived from building width/length ÷ default span.

**NEEDS_DATA:** Custom grid spacing, structural engineer input.

**Unlocks:** C4 Foundation Plan, structural drawings, column placement reference.

---

### 4.11 `columns`

**Purpose:** Structural columns placed at grid intersections or specific positions.

**Why it exists:** `structural_elements` stores `element_type = 'column'` with quantity but no position or section size. Columns table provides placement coordinates and section dimensions needed for structural plans.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Parent project |
| `floor_id` | UUID | NO | — | FK → `bim.floors.id` ON DELETE CASCADE | Floor level |
| `room_id` | UUID | YES | — | FK → `bim.rooms.id` ON DELETE SET NULL | Room containing column (NULL if in corridor/outside) |
| `grid_x_id` | UUID | YES | — | FK → `bim.structural_grids.id` ON DELETE SET NULL | X-axis grid line |
| `grid_y_id` | UUID | YES | — | FK → `bim.structural_grids.id` ON DELETE SET NULL | Y-axis grid line |
| `x_m` | NUMERIC(10,4) | NO | — | — | Exact X position |
| `y_m` | NUMERIC(10,4) | NO | — | — | Exact Y position |
| `column_label` | VARCHAR(20) | YES | — | — | e.g., 'C1', 'C2' |
| `section_width_m` | NUMERIC(6,4) | NO | `0.20` | — | Section width |
| `section_depth_m` | NUMERIC(6,4) | NO | `0.20` | — | Section depth |
| `section_type` | VARCHAR(20) | NO | `'rectangular'` | CHECK (`section_type IN ('rectangular', 'circular', 'L', 'T')`) | Section shape |
| `height_m` | NUMERIC(6,2) | NO | `2.80` | — | Column height (floor-to-floor) |
| `material` | VARCHAR(50) | NO | `'reinforced_concrete'` | — | Material |
| `catalog_ref` | VARCHAR(100) | YES | — | — | Reference to catalog_entries.code |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata (rebar spec, etc.) |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**Indexes:**
- `ix_bim_columns_project_floor` on `(project_id, floor_id)`
- `ix_bim_columns_grid_x` on `grid_x_id`
- `ix_bim_columns_grid_y` on `grid_y_id`

**Brief inference:**
- Place columns at grid intersections.
- Default section: 0.20 × 0.20m for residential (PRELIMINARY).
- Height = floor-to-floor height.

**NEEDS_DATA:** Structural engineer sizing, rebar specification.

**Unlocks:** C4 Foundation Plan, structural plan, A1 Floor Plan (column markers).

---

### 4.12 `footings`

**Purpose:** Foundation elements under columns and walls.

**Why it exists:** No foundation geometry exists. C4 Foundation Plan requires footing positions, dimensions, and types.

| Column | Type | Nullable | Default | FK / Constraint | Notes |
|--------|------|----------|---------|-----------------|-------|
| `id` | UUID PK | NO | `gen_random_uuid()` | — | UUIDMixin |
| `project_id` | UUID | NO | — | FK → `bim.projects.id` ON DELETE CASCADE | Parent project |
| `column_id` | UUID | YES | — | FK → `bim.columns.id` ON DELETE SET NULL | Column this footing supports (NULL for wall footings) |
| `wall_segment_id` | UUID | YES | — | FK → `bim.wall_segments.id` ON DELETE SET NULL | Wall this footing supports (NULL for column footings) |
| `footing_type` | VARCHAR(30) | NO | — | CHECK (`footing_type IN ('isolated', 'combined', 'strip', 'mat', 'pile_cap')`) | Foundation type |
| `footing_type_code` | VARCHAR(100) | YES | — | — | Reference to catalog: `catalog_entries.code` WHERE `kind = 'footing_type'` |
| `x_m` | NUMERIC(10,4) | NO | — | — | Center X position |
| `y_m` | NUMERIC(10,4) | NO | — | — | Center Y position |
| `depth_m` | NUMERIC(6,3) | NO | `0.30` | — | Footing depth below grade |
| `width_m` | NUMERIC(6,3) | NO | `1.00` | — | Footing width (X-direction) |
| `length_m` | NUMERIC(6,3) | NO | `1.00` | — | Footing length (Y-direction) |
| `bearing_capacity_kpa` | NUMERIC(8,2) | YES | — | — | Soil bearing capacity assumption |
| `material` | VARCHAR(50) | NO | `'reinforced_concrete'` | — | Material |
| `catalog_ref` | VARCHAR(100) | YES | — | — | Reference to catalog_entries.code |
| `properties` | JSONB | NO | `'{}'` | — | Non-core metadata (rebar spec, soil report ref) |
| `source_spec_id` | UUID | YES | — | FK → `bim.project_specs.id` ON DELETE SET NULL | Lineage |
| `design_run_id` | UUID | YES | — | — | Lineage |
| `status` | VARCHAR(20) | NO | `'preliminary'` | — | Lineage |
| `source` | VARCHAR(20) | NO | `'ai'` | — | Lineage |
| `confidence` | NUMERIC(3,2) | YES | — | — | Lineage |
| `created_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |
| `updated_at` | TIMESTAMPTZ | NO | `now()` | — | TimestampMixin |

**CHECK Constraint:** At least one of `column_id` or `wall_segment_id` should be non-null (application-level validation, not DB-level CHECK to allow flexibility).

**Indexes:**
- `ix_bim_footings_project_id` on `project_id`
- `ix_bim_footings_column_id` on `column_id`
- `ix_bim_footings_wall_segment_id` on `wall_segment_id`

**Brief inference:**
- Isolated footings under each column.
- Strip footings under exterior walls.
- Default size: 1.0 × 1.0m for isolated, strip width 0.60m.
- Default depth: 0.30m for shallow residential (PRELIMINARY).

**NEEDS_DATA:** Soil bearing capacity, structural engineer sizing.

**Unlocks:** C4 Foundation Plan, BOQ foundation quantities.

---

## 5. Type/Reference Catalog Seed Tables

These are new `kind` values for existing `catalog_entries` table. **No new tables needed.** These are seeded as rows in `bim.catalog_entries` with `kind` values:

| kind Value | Purpose | Example Entries |
|-----------|---------|-----------------|
| `wall_type` | Wall construction types | 'brick_100', 'brick_150', 'concrete_block_100', 'concrete_150', 'drywall_100' |
| `door_type` | Door specifications | 'wood_flush_0900x2100', 'wood_panel_0800x2100', 'aluminum_sliding_1800x2100', 'fire_rated_0900x2100' |
| `window_type` | Window specifications | 'aluminum_sliding_1200x1200', 'aluminum_casement_0600x1200', 'fixed_glass_1800x1200' |
| `electrical_device_type` | Electrical device specs | 'outlet_single_16a', 'outlet_double_16a', 'switch_single', 'switch_3way', 'downlight_led_7w' |
| `plumbing_fixture_type` | Plumbing fixture specs | 'toilet_western_dual_flush', 'sink_single_basin', 'shower_head_chrome', 'floor_drain_100mm' |
| `roof_type` | Roof construction specs | 'metal_sheet_gable', 'concrete_tile_hip', 'flat_concrete_waterproof' |
| `footing_type` | Foundation specifications | 'isolated_1000x1000x300', 'strip_600x300', 'pile_cap_1200x1200x500' |

**These seed rows go in `geometry_type_catalog_seed_v1.json`** and are loaded via the existing `seed_design_brief_catalog.py` pattern.

---

## 6. Mapping to Existing Tables

### 6.1 Room → room_boundary_vertices

```
Room (width_m, length_m)
  └── room_boundary_vertices[0..N] (ordered polygon)
        └── Derived: wall_segments[0..N]
              └── openings[0..N]
```

Room's `width_m` and `length_m` are the canonical source for rectangular rooms. `room_boundary_vertices` is the spatial representation. For non-rectangular rooms, vertices are canonical and area_sqm is recomputed.

### 6.2 RoomElement → openings, electrical_device_placements, plumbing_fixture_placements

```
RoomElement (element_type='door', quantity=2, catalog_ref='wood_flush_0900x2100')
  → openings × 2 (with position, dimensions, host wall)

RoomElement (element_type='outlet', quantity=4)
  → electrical_device_placements × 4 (with x,y,z coordinates)

RoomElement (element_type='toilet', quantity=1)
  → plumbing_fixture_placements × 1 (with x,y coordinates)
```

RoomElement is the abstract "what and how many." Runtime placement tables are the spatial "where exactly."

### 6.3 CatalogEntry → `*_type_code` / `catalog_ref` columns

Runtime geometry tables reference catalog entries via `catalog_ref` or `*_type_code` string columns matching `catalog_entries.code`. This is a soft reference (not FK) to allow flexibility — same pattern used by existing `RoomElement.catalog_ref`.

### 6.4 DrawingObject ← Generated from runtime geometry

```
wall_segments   → DrawingObject (source_table='wall_segments', source_id=wall.id)
openings        → DrawingObject (source_table='openings', source_id=opening.id)
elec_placements → DrawingObject (source_table='electrical_device_placements', source_id=placement.id)
```

DrawingObject's existing `source_table`/`source_id` polymorphic pattern already supports this. No schema change needed on DrawingObject.

### 6.5 GeneratorInput → reads from runtime geometry tables

Document generators currently read from Room/RoomElement. With runtime geometry, generators will read from:

| Generator | Primary Input Tables |
|-----------|---------------------|
| Floor Plan Generator | `room_boundary_vertices`, `wall_segments`, `openings` |
| Door Schedule Generator | `openings` (filtered by `opening_type = 'door'`) |
| Window Schedule Generator | `openings` (filtered by `opening_type = 'window'`) |
| Section Generator | `wall_segments`, `openings`, `roof_planes`, floors |
| Roof Plan Generator | `roof_planes` |
| Lighting RCP Generator | `electrical_device_placements` (filtered by `mounting = 'ceiling'`) |
| Receptacle Plan Generator | `electrical_device_placements` (filtered by `mounting = 'wall'`) |
| Foundation Plan Generator | `structural_grids`, `columns`, `footings` |
| Site Plan Generator | `site_boundary_vertices`, `room_boundary_vertices` (GF only) |

---

## 7. Brief Materialization Integration

### Flow

```
User Brief (natural language)
  │
  ▼
BriefMappingRun (AI parses → mapping_json)
  │
  ▼
ProjectSpec (structured spec_json)
  │
  ▼
Brief Materialization Service (existing)
  │ Currently creates: Floors, Rooms, RoomElements
  │ NEW: also creates preliminary geometry
  │
  ├── room_boundary_vertices (from Room.width_m × length_m)
  ├── wall_segments (from boundary vertices + default wall type)
  ├── openings (from RoomElements where element_type in ('door','window'))
  ├── electrical_device_placements (from ElectricalLoads + quantity expansion)
  ├── plumbing_fixture_placements (from PlumbingFixtures + quantity expansion)
  ├── roof_planes (from building footprint + roof type in brief)
  ├── site_boundary_vertices (from site dimensions in brief, if provided)
  ├── structural_grids (from building dimensions ÷ default span)
  ├── columns (at grid intersections)
  └── footings (under columns)
```

### Fields Inferred from Brief vs. Requiring User Input

| Field | Inferable from Brief | Requires User Input |
|-------|---------------------|---------------------|
| Room boundary polygon | ✅ For rectangular rooms | Non-rectangular shapes |
| Wall thickness | ✅ Default 150mm | Custom wall types |
| Wall height | ✅ Default 2.80m | Custom ceiling heights |
| Opening dimensions | ✅ Default sizes per type | Custom sizes |
| Opening positions | ⚠️ Evenly distributed (preliminary) | Exact positions |
| Device placement (x,y) | ⚠️ Centroid/wall-center heuristic | Exact positions |
| Fixture placement (x,y) | ⚠️ Against-wall heuristic | Exact layout |
| Roof slope | ✅ Default 25° for gable | Custom roof design |
| Roof material | ❌ | Always user input |
| Site boundary | ⚠️ Rectangle from area | Survey data |
| Grid spacing | ✅ Default 3-4m spans | Structural engineer |
| Column sizes | ⚠️ Default 200×200mm | Structural engineer |
| Footing sizes | ⚠️ Default 1.0×1.0m | Structural engineer |

**All auto-generated rows MUST have `status = 'preliminary'`, `source = 'ai'`, and appropriate `confidence` (0.50–0.70).**

---

## 8. Migration Order

### Phase 20: BIM Geometry Runtime (single migration)

Migration `020_bim_geometry_runtime.py` creates tables in dependency order:

```
1. room_boundary_vertices  (depends on: rooms, projects, floors, project_specs)
2. wall_segments            (depends on: rooms, projects, floors, project_specs, self-ref)
3. openings                 (depends on: wall_segments, rooms, projects, floors, project_specs)
4. electrical_device_placements (depends on: rooms, projects, floors, electrical_loads, electrical_circuits, wall_segments, project_specs)
5. plumbing_fixture_placements  (depends on: rooms, projects, floors, plumbing_fixtures, wall_segments, project_specs)
6. pipe_routes              (depends on: projects, floors, rooms, plumbing_segments, project_specs)
7. site_boundary_vertices   (depends on: projects, project_specs)
8. roof_planes              (depends on: projects, floors, project_specs)
9. roof_plane_boundary_vertices (depends on: roof_planes, projects)
10. structural_grids        (depends on: projects, project_specs)
11. columns                 (depends on: projects, floors, rooms, structural_grids, project_specs)
12. footings                (depends on: projects, columns, wall_segments, project_specs)
```

### Catalog Seeds (separate operation)

After migration, seed `catalog_entries` with new `kind` values for type catalogs. This uses the existing seeding pattern (`run_all_seeds.py`).

---

## 9. Backward Compatibility Plan

### No Breaking Changes

1. **Existing tables are NOT modified.** Room, RoomElement, ElectricalLoad, PlumbingFixture, StructuralElement — all remain unchanged.
2. **Existing API responses are NOT modified.** Export API response shape is preserved.
3. **DrawingObject schema is NOT modified.** It already supports `source_table`/`source_id` polymorphism.
4. **catalog_entries schema is NOT modified.** New seed rows use existing `kind` column.

### Incremental Adoption

1. **Phase 1:** Create tables + seed catalog types. All runtime geometry rows are optional.
2. **Phase 2:** Update `brief_materialization.py` to generate preliminary geometry.
3. **Phase 3:** Update document generators to read from runtime geometry tables (fallback to current behavior when geometry is absent).
4. **Phase 4:** Add canvas UI for user editing of geometry (drag walls, place devices).

### RoomElement Coexistence

RoomElement continues to function as the abstract element registry. Runtime geometry tables extend it with spatial data. The relationship is:

```
RoomElement (element_type='door', quantity=2)  ← abstract registry (what)
openings (2 rows with positions, dimensions)     ← spatial instances (where)
```

Both coexist indefinitely. RoomElement is the summary; runtime tables are the detail.

---

## 10. Test Plan

### Unit Tests

1. **Vertex ordering:** Verify room boundary vertices form a valid closed polygon (shoelace formula for area matches Room.area_sqm).
2. **Wall segment generation:** Verify 4 wall segments generated from 4 boundary vertices for rectangular room.
3. **Opening constraints:** Verify opening width ≤ wall segment length. Verify `position_along_wall_m` is within wall segment bounds.
4. **Device placement bounds:** Verify device (x,y) is within room boundary polygon.
5. **Cascade delete:** Verify deleting a room cascades to boundary vertices, wall segments, openings, device placements, fixture placements.
6. **Adjacent wall link:** Verify `adjacent_wall_segment_id` references a wall in a different room.
7. **Grid uniqueness:** Verify `(project_id, axis_label, axis_direction)` uniqueness.
8. **Footing under column:** Verify footing position matches column position when `column_id` is set.

### Integration Tests

1. **Brief → Geometry pipeline:** Brief with 2-bedroom house → verify all 11 table types are populated with preliminary data.
2. **Geometry → DrawingObject:** Verify document generator reads from wall_segments and produces DrawingObjects with correct `source_table`/`source_id`.
3. **Export roundtrip:** Verify export API still works with geometry-backed DrawingObjects.

### Scenario Test Fixture

A complete test scenario (`geometry_scenario_a_v1.json`) provides:
- 1 project with 1 floor, 3 rooms (living room, bedroom, bathroom)
- Room boundary vertices for each room
- Wall segments with adjacency links
- Doors and windows in wall segments
- Electrical device placements
- Plumbing fixture placements (bathroom only)
- Roof planes (2-plane gable)
- Site boundary
- Structural grid (3×2)
- Columns at intersections
- Footings under columns

---

## 11. Risks and Open Questions

### Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| Coordinate precision drift during polygon operations | Medium | Use NUMERIC(10,4) — 0.1mm precision. Avoid float. |
| Performance with large vertex sets | Low | Residential projects have <100 vertices per floor. Index on project_id + floor_id. |
| Adjacent wall consistency | Medium | Application-level validation. Consider DB trigger for thickness matching in future. |
| Preliminary geometry misleading users | High | Always display status badge. UI must show "PRELIMINARY — Not verified by engineer" for AI-generated geometry. |
| Migration size (11 new tables) | Medium | Single migration with explicit ordering. Tested in staging first. |

### Open Questions

| # | Question | Impact | Owner |
|---|----------|--------|-------|
| 1 | Should `floor_elevation_m` be added to the `floors` table? Sections need absolute floor elevations. | A6 Section generator requires this. Propose adding to Floor in a separate micro-migration. | Architect |
| 2 | Should multi-story wall segments share a `wall_group_id` for vertical continuity? | Relevant for multi-story buildings where walls are stacked. Not needed for single-story. | Structural |
| 3 | How should curved walls be represented? `is_arc_midpoint` on boundary vertices? Or separate arc segment type? | Rare in residential Thai construction. Current design uses `is_arc_midpoint` flag. | Architect |
| 4 | Should pipe routes have a graph structure (node-edge) instead of independent segments? | Would improve routing optimization. Current design uses independent segments for simplicity. | MEP |
| 5 | Should structural grids support non-orthogonal (angled) grid lines? | Rare in residential. Current design assumes orthogonal X/Y grids only. | Structural |
| 6 | How should staircase/elevator openings be modeled? | Not in scope for v1. Could be modeled as a special `opening_type` or separate table. | Architect |
| 7 | Should `room_boundary_vertices` support 3D (floor ramps, split levels)? | v1 assumes flat floor planes. Z is implicit from floor elevation. | Architect |

---

## 12. Current/Future Split Summary

### Current (What Exists)

| Capability | Status |
|-----------|--------|
| Room dimensions (width × length) | ✅ In production |
| Element counts per room | ✅ In production (RoomElement) |
| Electrical loads per room | ✅ In production |
| Plumbing fixtures per room | ✅ In production |
| Structural elements per room | ✅ In production |
| Catalog types and pricing | ✅ In production |
| Drawing export pipeline | ✅ In production |
| Design run tracking | ✅ In production |

### Future (What This Handoff Adds)

| Capability | Status After Migration |
|-----------|----------------------|
| Room boundary polygons | 🆕 Available (preliminary from brief) |
| Wall segments with geometry | 🆕 Available (preliminary from brief) |
| Door/window placement on walls | 🆕 Available (preliminary from brief) |
| Electrical device coordinates | 🆕 Available (preliminary from brief) |
| Plumbing fixture coordinates | 🆕 Available (preliminary from brief) |
| Pipe routing geometry | 🆕 Schema ready (NEEDS_DATA — engineering) |
| Roof geometry | 🆕 Available (preliminary from brief) |
| Site boundary | 🆕 Schema ready (NEEDS_DATA for survey) |
| Structural grids | 🆕 Available (preliminary from brief) |
| Column positions | 🆕 Available (preliminary from brief) |
| Foundation geometry | 🆕 Available (preliminary from brief) |

### Document Generator Readiness After Migration

| Document | Pre-Migration | Post-Migration |
|----------|--------------|----------------|
| A1 Floor Plan | ❌ Fake geometry | ✅ Real geometry (preliminary) |
| A3 Door Schedule | ❌ No wall host data | ✅ Real schedule data |
| A4 Window Schedule | ❌ No wall host data | ✅ Real schedule data |
| A6 Section | ❌ No wall/roof heights | ⚠️ Needs floor_elevation_m on Floor table |
| A7 Roof Plan | ❌ No roof data | ✅ Real geometry (preliminary) |
| E3 Lighting RCP | ❌ No device positions | ✅ Real positions (preliminary) |
| E4 Receptacle Plan | ❌ No device positions | ✅ Real positions (preliminary) |
| C4 Foundation Plan | ❌ No foundation data | ✅ Real geometry (preliminary) |
| X3 Site Plan | ❌ No site data | ⚠️ NEEDS_DATA (survey) |

---

## 13. Files Proposed

| File | Location | Purpose |
|------|----------|---------|
| This document | `src/docs/antigravity/DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md` | Design handoff |
| Migration draft | `scratch/proposed_020_bim_geometry_runtime.py.txt` | Alembic migration (text only, not active) |
| Catalog seed | `src/database/seeds/geometry_type_catalog_seed_v1.json` | Reference catalog seed data |
| Catalog seed runner | `src/database/seeds/seed_geometry_type_catalog.py` | Upserts geometry type catalog rows into `bim.catalog_entries` |
| Test fixture | `src/backend/tests/fixtures/geometry_scenario_a_v1.json` | Integration test scenario |

---

*End of design handoff. All assumptions marked. All NEEDS_DATA fields identified. Ready for team review.*

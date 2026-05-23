# SCAFFOLD — Document Generator Implementation Guide (LOD 300 ↔ Real Code)

**Document:** `SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
**Created:** 2026-05-22
**Status:** LOCKED v1.0
**Audience:** Cipher (implementer) + AI agent + reviewer + นายท่าน
**Bridges:** `DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md` (real code) ↔
            `SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md` Parts 1+2 (LOD 300 dream)
**Stance:** Honest tiering. Pragmatic engineer. Respect the 7 Non-Negotiable Rules.

---

## 0. How to Read This Guide (start here)

```
This guide answers ONE question:
   "We have 16 working generators (real code).
    We have a 22-document LOD 300 spec (the dream).
    HOW do we get from here to there, honestly, on the real pipeline?"

It does NOT:
   - invent DB fields (Rule 3)
   - claim a doc is done when source data is missing (Rule 5)
   - fake calculation values (Rule 4)

It DOES:
   - map each LOD 300 requirement onto real GeneratorInput fields
   - tier every document: CURRENT / PRODUCT-FIX / FUTURE
   - give the exact DB migration needed to unblock the FUTURE tier
   - sequence the work so current docs are correct before new ones
   - specify parse-based tests (Rule 7)
```

### 0.1 The 7 Non-Negotiable Rules (from the handoff — never violate)

```
R1. Do not weaken tests to pass.
R2. Do not use mock data for live acceptance proof.
R3. Do not add fake fields to GeneratorInput just to satisfy a layout.
R4. Do not ask the user for derived values (AC count, breaker, pump) —
    derive from rooms + assumptions.
R5. Do not pretend voltage drop, conduit, wall placement, roof framing,
    or foundation layout exist if the DB lacks the source.
R6. Every document carries lineage: project_id, design_run_id, export_id,
    document_code, source spec.
R7. Every PASS is backed by parseable artifact evidence, not CI status.

These rules WIN over the LOD 300 spec wherever they conflict.
A beautiful LOD 300 layout that needs fake data = NOT shippable.
```

---

## Table of Contents

```
PART A — THE BRIDGE MODEL
1. The Three Tiers (CURRENT / PRODUCT-FIX / FUTURE)
2. The Reality Gap Map (LOD 300 wants vs code has)
3. The GeneratorInput Field Inventory

PART B — PER-DOCUMENT MAPPING (all 22)
4. Architecture (A1-A7)
5. Civil (C1-C4)
6. Electrical (E1-E5)
7. Sanitary (S1-S3)
8. Cross-Discipline (X1-X3)

PART C — THE DB UNBLOCK
9. The Opening Model Migration (unblocks the FUTURE tier)
10. Other Product-Data Decisions

PART D — EXECUTION
11. Implementation Order (sequenced, dependency-aware)
12. The mojibake Fix (do this first)
13. Test Strategy per Tier
14. Definition of Done per Document
15. Glossary
```

---

# PART A — THE BRIDGE MODEL

## 1. The Three Tiers

Every LOD 300 requirement falls into exactly one tier. This is the honest core.

```
┌──────────────────────────────────────────────────────────────────┐
│ TIER 1 — CURRENT                                                   │
│ "The data EXISTS in GeneratorInput/calc_results. Build it now."    │
│ Action: implement the LOD 300 layout against real fields.          │
│ Test: full parse-based assertions, marked @current.                │
├──────────────────────────────────────────────────────────────────┤
│ TIER 2 — PRODUCT-FIX                                               │
│ "The data is DERIVABLE but a calculator/field must be added first."│
│ Action: add the calc field honestly, THEN build the layout.        │
│ Test: NEEDS_CALC until the calc lands, then @current.              │
│ Example: panel pole count, IC rating, conduit size.                │
├──────────────────────────────────────────────────────────────────┤
│ TIER 3 — FUTURE                                                    │
│ "The data DOES NOT EXIST and needs a DB/model change."             │
│ Action: design the layout, mark fields NEEDS_DATA, ship the part   │
│         that IS supported, keep the rest @future.                  │
│ Test: @future (skipped) for unsupported parts; @current for parts  │
│       that work.                                                   │
│ Example: door/window wall placement (needs Opening model).         │
└──────────────────────────────────────────────────────────────────┘

RULE OF THUMB:
   Can I compute it from rooms + spec + assumptions?  → TIER 1 or 2
   Do I need to know WHERE on a wall something sits?   → TIER 3
```

### 1.1 Why Tiering Matters (the honest engineer's reason)

```
Without tiering, two failures happen:

FAILURE A — Faking it:
   Layout needs "door at x=2400 on north wall."
   DB doesn't have it. Tempted to make up a position.
   → Violates R5. Engineer reviews → "this placement is wrong" → trust gone.

FAILURE B — Blocking everything:
   "Door schedule needs wall placement → we can't do ANY door schedule."
   → Wrong. A door SCHEDULE (table of door types/sizes/counts) is TIER 1.
     A door PLACEMENT PLAN (where on the wall) is TIER 3.
   → Tiering lets us ship the schedule now, defer the placement.

Tiering = ship what's real, defer what's not, never fake.
```

---

## 2. The Reality Gap Map

What LOD 300 wants vs what the code actually has.

```
LOD 300 REQUIREMENT          REAL CODE STATUS              TIER
──────────────────────────────────────────────────────────────────
Room geometry (w×l, area)    rooms[] has width_m/length_m  1 CURRENT
Room type                    rooms[].room_type             1 CURRENT
Floor grouping               floors + floor_number         1 CURRENT
Electrical circuits          electrical.circuits           1 CURRENT
Breaker/wire sizing          select_breaker/select_wire    1 CURRENT
Demand load                  electrical.total_demand_w     1 CURRENT
Sanitary demand/tank/pump    sanitary.{daily_demand,tank,  1 CURRENT
                             pump_power_w, wsfu, dfu}
Civil loads                  civil.{slab_dead_load,        1 CURRENT
                             room_live_loads, footing}
BOQ items + traces           boq_items[] + quantity_traces 1 CURRENT
Solar sizing                 solar.{pv_kw, panel_count}    1 CURRENT
HVAC AC rooms                hvac.ac_rooms                 1 CURRENT
──────────────────────────────────────────────────────────────────
Panel pole count             not in circuit output         2 PRODUCT-FIX
IC rating (kA)               not in circuit output         2 PRODUCT-FIX
Conduit size/type            not in circuit output         2 PRODUCT-FIX
Feeder cable sizing          not in output                 2 PRODUCT-FIX
Connected VA (true PF)       power_w approximates PF=1      2 PRODUCT-FIX
Phase assignment (3φ)        not split L1/L2/L3            2 PRODUCT-FIX
Beam/column/slab tables      civil has loads, not member   2 PRODUCT-FIX
                             design tables
Voltage drop                 no route length per circuit   2 PRODUCT-FIX
──────────────────────────────────────────────────────────────────
Door/window wall placement   RoomElement = qty only,        3 FUTURE
                             no wall-face position
Outlet/switch placement      no device placement model     3 FUTURE
Lighting fixture grid        no ceiling grid model          3 FUTURE
True wall-face sections      no opening geometry            3 FUTURE
Foundation grid layout       no column grid geometry        3 FUTURE
Roof ridge/valley geometry   no roof model                 3 FUTURE
Site boundary geometry       rectangular assumption only    3 FUTURE
```

### 2.1 The Key Insight

```
TIER 1 covers ALL the SCHEDULES + CALCULATIONS + BOQ.
TIER 2 covers the DEEPER calc fields (derivable, just not yet computed).
TIER 3 is ONLY the GEOMETRY/PLACEMENT (the "where on the wall" problem).

So LOD 300 for SCAFFOLD splits cleanly:
   - Tables/calcs → mostly TIER 1-2 → achievable on current pipeline
   - Drawings with precise placement → TIER 3 → needs Opening model

This is GOOD NEWS: most LOD 300 "depth" (member tables, phase split,
full pump calc) is TIER 1-2, not blocked by DB.
```

---

## 3. The GeneratorInput Field Inventory

The ONLY fields a generator may use (Rule 3 — no inventing).

```python
# from src/backend/app/services/generators/base.py
@dataclass
class GeneratorInput:
    project_id: uuid.UUID          # → lineage (R6)
    project_name: str              # → title block
    project_code: str              # → title block
    design_run_id: uuid.UUID       # → lineage (R6)
    spec_version: int              # → revision tracking
    export_id: uuid.UUID | None    # → lineage (R6), include in audit text
    rooms: list[dict]              # → see room dict below
    calc_results: dict             # → keyed by discipline
    boq_items: list[dict]          # → BOQ rows
    has_solar: bool                # → solar circuits/zones
    has_ev: bool                   # → EV circuit
    spec_json: dict                # → original spec (orientation, site, etc.)
```

### 3.1 The room dict (what each room actually carries)

```python
{
    "id": uuid,
    "name": str,
    "type": str,            # = room_type
    "room_type": str,       # bedroom/bathroom/kitchen/living/...
    "width_m": float,       # defaults 3.0 if null
    "length_m": float,      # defaults 4.0 if null
    "area_m2": float,
    "floor_id": uuid,
    "floor_name": str,
    "floor_number": int,
}
```

### 3.2 calc_results keys (per discipline — from handoff §8)

```python
calc_results["architecture"]  # rooms, total_nua_m2, gfa_m2, circulation_m2,
                              # usable_m2, floor_count
calc_results["electrical"]    # circuits[], total_connected_w, total_demand_w,
                              # demand_factor, main_breaker_a, main_current_a,
                              # spare_capacity_pct
calc_results["sanitary"]      # daily_demand_l, tank, wsfu, dfu_total, septic,
                              # fixture_count, pump_power_w
calc_results["civil"]         # slab_dead_load_kn_m2, room_live_loads,
                              # total_live_load_kn, floor_load_combination_kn,
                              # footing, water_tank_load, solar_roof_load
calc_results["solar"]         # pv_kw, panel_count, roof_area, inverter,
                              # string_voc, mppt, daily_kwh
calc_results["hvac"]          # ac_rooms[], total_btu, outdoor_unit_weight_kg
```

### 3.3 The circuit dict (electrical.circuits[] — the LOAD-SCHEDULE source)

```python
{
    "name": str,            # "AC Bedroom 1"
    "type": str,            # "air_conditioner" / "lighting" / "socket"
    "power_w": float,
    "current_a": float,
    "wire_mm2": float,
    "ampacity_a": float,
    "mcb_a": float,
    "utilization_pct": float,
}
# NOTE: pole, IC, conduit, feeder, VA, phase = NOT here (TIER 2 to add)
```

---

# PART B — PER-DOCUMENT MAPPING

For each document: tier, source fields, what's CURRENT, what needs PRODUCT-FIX,
what's FUTURE, and the test gate.

## 4. Architecture (A1-A7)

### 4.1 A1 — Floor Plans (FLR-PLAN-PDF + FLR-PLAN-DXF)

```
OVERALL TIER: 1 CURRENT (geometry) + 3 FUTURE (precise openings)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Room rectangles + labels     rooms[] w×l, name, area      1 CURRENT
Room area annotation         rooms[].area_m2              1 CURRENT
Floor grouping               floor_number                 1 CURRENT
Wall outlines (room bounds)  derived from room rects      1 CURRENT
Wall hatch/poché             wall_type default by convention 1 CURRENT
North arrow                  spec_json.site.orientation   1 CURRENT
Scale bar                    fixed (drawing scale)        1 CURRENT
Room dimension strings       rooms[] w×l                  1 CURRENT
Overall dimensions           sum of room bounds           1 CURRENT
Legend                       static (symbols used)        1 CURRENT
FFL per floor                floor_number × floor_height  1 CURRENT
Stair (UP arrow, treads)     derived if stair room exists 1 CURRENT
─────────────────────────────────────────────────────────────────
Door symbol + swing + tag    NO wall placement            3 FUTURE
Window symbol + tag          NO wall placement            3 FUTURE
Fixtures (WC, lavatory)      NO placement within room     3 FUTURE
                             (can place SCHEMATICALLY by
                              room type as approximation)
Furniture schematic          NO placement                 3 FUTURE
Section markers (A-A,B-B)     needs section line model     3 FUTURE

HONEST IMPLEMENTATION:
   CURRENT A1 = room layout + dimensions + labels + FFL + north + legend.
   This is a real LOD 200→250 floor plan (room-accurate, not opening-accurate).

   For doors/windows/fixtures: TWO honest options —
   (a) SCHEMATIC placement: place a generic door on the shortest shared wall
       between rooms, a window on the longest exterior wall, fixtures at
       conventional positions by room type. MARK the sheet:
       "Openings shown schematically — placement not from model (NEEDS_DATA: Opening model)"
   (b) OMIT openings, mark NEEDS_DATA. Cleaner but less useful.

   RECOMMENDED: (a) schematic + clear annotation. Engineer adjusts placement.
   This matches DoD Level 2 "time-saving" — engineer moves doors, doesn't draw them.

   ⚠ NEVER claim opening placement is model-derived when it's schematic (R5).

TEST GATE:
   @current: room count = rooms[], dimension strings ≥ 4, FFL labels = floor_count,
             north arrow present, legend present, no mojibake, audit tag.
   @future:  door/window placement matches a real Opening model (skipped until §9).
```

### 4.2 A2 — Elevations (missing generator)

```
OVERALL TIER: 2 PRODUCT-FIX (massing derivable) + 3 FUTURE (opening positions)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Building outline + height    floor_count × floor_height   2 PRODUCT-FIX
Ground line                  fixed FFL=0                  1 CURRENT
FFL lines per floor          floor_number                 1 CURRENT
Floor-to-floor dimensions    floor_height assumption      1 CURRENT
Roof profile                 NO roof model                3 FUTURE
Windows/doors on face        NO wall-face placement       3 FUTURE
Material notes               spec defaults                1 CURRENT

HONEST IMPLEMENTATION:
   A2 needs a massing model (building envelope from floor stack).
   PRODUCT-FIX: derive envelope from floor footprint + floor heights.
   Openings + roof: TIER 3, mark NEEDS_DATA.
   → A2 can show: box elevation with FFL lines + heights + material notes.
   → Cannot show: accurate window positions, roof shape. Mark these.

   VERDICT: design the spec, build the massing part, keep openings/roof @future.
   Until massing model exists, A2 is @future overall.

TEST GATE: @future until massing model lands.
```

### 4.3 A3 — Door Schedule (partial via BOQ-DW)

```
OVERALL TIER: 1 CURRENT (counts/types) + 3 FUTURE (per-instance location)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Door types + sizes           catalog defaults by room     1 CURRENT
Door count per type          derived from room adjacency  1 CURRENT
Material/frame/hardware       catalog defaults             1 CURRENT
Quantity                     count                        1 CURRENT
Location (which rooms)        room adjacency (approximate) 2 PRODUCT-FIX
Per-instance ID + placement  NO Opening model             3 FUTURE

HONEST IMPLEMENTATION:
   A door SCHEDULE (table of types/sizes/counts/materials) is TIER 1.
   We can derive: every interior room needs a door, bathroom 700mm,
   bedroom 800mm, main entry 900mm (BIM Convention §11).
   Count by room type. Assign type-level IDs (D-INT-700, D-EXT-900).

   What we CAN'T do: per-door instance with exact wall position (TIER 3).
   But a SCHEDULE doesn't need position — it needs types + counts.

   VERDICT: A3 is shippable NOW as a type-based door schedule.
   This SPLITS from BOQ-DW (which mixes door+window in BOQ format).

   ⚠ Use type-level IDs, not fake per-instance positions.

TEST GATE:
   @current: every room-adjacency-implied door type present, sizes per
             convention, counts match room count logic, no mojibake.
```

### 4.4 A4 — Window Schedule (partial via BOQ-DW)

```
OVERALL TIER: 1 CURRENT (types/counts) + 3 FUTURE (placement)

Same logic as A3. A window SCHEDULE is type+count, not placement.

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Window types + sizes         catalog defaults by room     1 CURRENT
Sill/head heights            BIM Convention §11 defaults  1 CURRENT
Count per room type          living/bedroom get windows   1 CURRENT
Glass/frame                  catalog defaults             1 CURRENT
Per-instance placement       NO Opening model             3 FUTURE

HONEST IMPLEMENTATION:
   Derive: living/bedroom get windows (sill 900), bathroom (sill 1500),
   kitchen window. Type-based IDs (W-LIV-1500x1200).
   Shippable NOW as type-based schedule.

TEST GATE:
   @current: window types per room logic, sill/head from convention,
             counts present, no mojibake.
```

### 4.5 A5 — Architecture BOQ (BOQ-ARCH)

```
OVERALL TIER: 1 CURRENT

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Quantities                   boq_items[] + quantity_traces 1 CURRENT
Trade grouping               boq_items[].section          1 CURRENT
Unit prices                  boq_items[] prices           1 CURRENT
Trace columns                quantity_traces              1 CURRENT
Totals                       sum                          1 CURRENT
Thai labels                  ⚠ mojibake risk              fix in §12

HONEST IMPLEMENTATION:
   Fully TIER 1. The gap is QUALITY not data:
   - group by trade section (Earthwork/Concrete/Masonry/...)
   - add trace columns (where quantity came from)
   - FIX Thai mojibake (§12) — this is the known bug
   - prices: if 0, show source note, don't hide

TEST GATE:
   @current: section grouping present, every row has quantity (real number),
             trace column populated, total = SUM, no mojibake, _metadata sheet.
```

### 4.6 A6 — Building Sections (missing generator)

```
OVERALL TIER: 3 FUTURE (needs assemblies + section cut model)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Section cut geometry         NO section line model        3 FUTURE
Wall/floor/roof assemblies   NO assembly model            3 FUTURE
FFL labels                   floor_number                 1 CURRENT
Ceiling heights              floor_height assumption       1 CURRENT

HONEST IMPLEMENTATION:
   A true building section requires cutting through the 3D model.
   We have rooms (2D rects) + floor stack — NOT wall assemblies or a cut model.

   What's possible NOW: a SCHEMATIC section (floor levels as horizontal bands,
   FFL labels, ceiling heights, generic wall thickness). NOT a real cut.

   VERDICT: A6 is @future for true LOD 300. A schematic stack diagram is
   possible as a PRELIMINARY placeholder, clearly marked NEEDS_DATA.

   ⚠ Do not claim wall/roof assembly detail that doesn't exist (R5).

TEST GATE: @future until assembly + section model lands.
```

### 4.7 A7 — Roof Plan (missing generator)

```
OVERALL TIER: 3 FUTURE (needs roof model)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Roof outline (footprint)     top floor room bounds        2 PRODUCT-FIX
Roof type/pitch              NO roof model                3 FUTURE
Ridge/valley/hip geometry    NO roof model                3 FUTURE
Slope arrows                 NO roof model                3 FUTURE
Drainage/downspouts          NO roof model                3 FUTURE
Solar zone                   has_solar + roof_area        2 PRODUCT-FIX

HONEST IMPLEMENTATION:
   Roof outline (footprint + eave offset) = derivable from top floor.
   Everything else (pitch, ridge, drainage) needs a roof model = TIER 3.

   VERDICT: A7 is @future. Footprint-only roof outline is too thin to ship
   as LOD 300. Mark NEEDS_DATA: roof model.

TEST GATE: @future until roof model lands.
```

## 5. Civil (C1-C4)

### 5.1 C1 — Structural Calculation (STR-CALC) ← the deepening

```
OVERALL TIER: 1 CURRENT (loads) + 2 PRODUCT-FIX (member tables)

This is the KEY balance fix from the Detail Spec. C1 must gain beam/column/
slab tables. Honest status of each:

LOD 300 section              Source                       Tier
──────────────────────────────────────────────────────────────────
§A Materials                 civil defaults (Fc', Fy)     1 CURRENT
§B Loads (DL/LL/W)           civil.slab_dead_load,        1 CURRENT
                             room_live_loads,
                             floor_load_combination_kn
§C BEAM table                NO per-beam design           2 PRODUCT-FIX
§D COLUMN table              NO per-column design          2 PRODUCT-FIX
§E SLAB table                slab_dead_load (partial)      2 PRODUCT-FIX
§F Foundation summary        civil.footing                1 CURRENT
§G Load combinations         floor_load_combination_kn    1 CURRENT (partial)

HONEST IMPLEMENTATION:
   CURRENT C1 = materials + loads + footing summary + load combo. Real.

   The Detail Spec wants beam/column/slab DESIGN TABLES. The handoff says
   civil has LOADS but not MEMBER DESIGN. This is TIER 2 (PRODUCT-FIX):

   To add §C/§D/§E honestly, the civil calculator must compute member design:
   - beams: from floor spans + loads → size + rebar (a real calc, derivable)
   - columns: from tributary area + floors → axial → size + rebar
   - slabs: from span + load → thickness + rebar

   This is REAL engineering math the calculator CAN do from existing inputs
   (spans from room geometry, loads already computed). It is NOT inventing data —
   it's computing what a structural engineer computes.

   PRODUCT-FIX STEPS:
   1. Add member-design functions to civil calculator
      (beam_design, column_design, slab_design)
   2. Persist results in calc_results["civil"]["beams"/"columns"/"slabs"]
   3. THEN C1 generator renders the tables

   ⚠ Until the calc lands, §C/§D/§E show NEEDS_CALC, not fake numbers (R4, R5).

   VERDICT: ship CURRENT C1 (loads + footing) now; add member tables as
   PRODUCT-FIX. This is the honest path to the Detail Spec's "deepened C1."

TEST GATE:
   @current: materials, loads, footing summary, ≥ 3 formulas, audit tag.
   @needs_calc → @current (after PRODUCT-FIX): beam rows ≥ 1, column rows ≥ 1,
             slab rows ≥ 1, each member has size + rebar.
```

### 5.2 C2 — Rebar Schedule (REBAR-SCHEDULE)

```
OVERALL TIER: 1 CURRENT (footing) + 2 PRODUCT-FIX (full members)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Footing rebar                civil.footing (simplified)   1 CURRENT
Bending shapes               default shape codes          1 CURRENT
Total steel weight           computed                     1 CURRENT
Beam/column rebar rows       depends on C1 PRODUCT-FIX     2 PRODUCT-FIX

HONEST IMPLEMENTATION:
   CURRENT C2 = footing rebar (already exists, simplified).
   Full member rebar depends on C1's beam/column tables (§5.1 PRODUCT-FIX).
   Once C1 computes members, C2 cross-references them.

TEST GATE:
   @current: footing rebar rows, bending shapes, total weight, no mojibake.
   @future-linked: member rebar rows = C1 member count (after C1 fix).
```

### 5.3 C3 — Load Combinations (partial in civil)

```
OVERALL TIER: 2 PRODUCT-FIX

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
6 combinations (U1-U6)       floor_load_combination_kn    2 PRODUCT-FIX
                             (partial — not all 6 explicit)
Per-member governing combo   depends on C1 members        2 PRODUCT-FIX
Worst-case envelope          derivable                    2 PRODUCT-FIX

HONEST IMPLEMENTATION:
   civil has a load combination value but not the explicit 6-combo table.
   PRODUCT-FIX: civil calculator emits all 6 LRFD combos (1.4D, 1.2D+1.6L, etc.)
   as a structured list. This is standard code math (ACI/TIS) — derivable from
   existing DL/LL/W, NOT new data.

   VERDICT: dedicated C3 doc is PRODUCT-FIX. Emit the 6-combo table from
   existing loads. Ship after the calc emits the structured combos.

TEST GATE: @needs_calc → @current: assert U1-U6 present, worst-case identified.
```

### 5.4 C4 — Foundation Plan (missing geometry source)

```
OVERALL TIER: 1 CURRENT (footing schedule) + 3 FUTURE (plan layout)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Footing sizes                civil.footing                1 CURRENT
Footing schedule table       civil.footing                1 CURRENT
Soil assumption              default Bangkok clay         1 CURRENT
Bearing capacity             default                      1 CURRENT
Footing PLAN layout          NO column grid geometry      3 FUTURE
Column position markers      NO grid model                3 FUTURE
Grade beam routing           NO geometry                  3 FUTURE

HONEST IMPLEMENTATION:
   A foundation SCHEDULE (footing sizes/rebar/soil) is TIER 1.
   A foundation PLAN (positions on a grid) needs column grid geometry = TIER 3.

   VERDICT: ship a foundation SCHEDULE + soil block + engineer notes NOW
   (TIER 1, no plan view). The plan VIEW with positioned footings is @future
   until a column grid model exists.

   ⚠ Don't draw footings at made-up positions (R5). Schedule is honest;
   positioned plan is not (yet).

TEST GATE:
   @current: footing schedule rows, soil block, bearing capacity, engineer note.
   @future: positioned plan (needs grid model).
```

## 6. Electrical (E1-E5)

### 6.1 E1 — SLD + Panel Schedule (SLD)

```
OVERALL TIER: 1 CURRENT (data) + 2 PRODUCT-FIX (true diagram + deeper fields)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Circuits + breaker + wire    electrical.circuits          1 CURRENT
Main breaker                 electrical.main_breaker_a    1 CURRENT
Connected/demand load        total_connected/demand_w     1 CURRENT
Panel schedule table         circuits                     1 CURRENT
Diagram LAYOUT (not prose)   needs diagram renderer       2 PRODUCT-FIX
Grounding/bonding            partial in earthing calc     2 PRODUCT-FIX
Feeder sizing (sub-panels)   not computed                 2 PRODUCT-FIX

HONEST IMPLEMENTATION:
   The handoff says SLD is currently "text diagram + table" — NOT a true
   single-line diagram. The data is all CURRENT; the gap is RENDERING.

   PRODUCT-FIX: build a diagram-first renderer (boxes + lines for
   source→meter→main→RCD→branches) using existing circuits data.
   This is a rendering improvement, not new data.

   VERDICT: data is ready (TIER 1). Convert prose→diagram (PRODUCT-FIX,
   rendering only). Bonding/feeder are deeper PRODUCT-FIX.

TEST GATE:
   @current: circuits ≥ 4, main breaker, demand load, panel table.
   @product-fix: assert diagram entities (boxes/lines), not just text blob.
```

### 6.2 E2 — Load Schedule (LOAD-SCHEDULE) ← the phase split

```
OVERALL TIER: 1 CURRENT (8 cols) + 2 PRODUCT-FIX (panel-grade fields + phase)

This is the handoff's PRIORITY (§14.3). Current = 8 columns. Target = full
panel schedule. Honest field-by-field (from handoff §8):

Target field          Current source            Tier
──────────────────────────────────────────────────────────────────
CKT NO                index over circuits        1 CURRENT
DESCRIPTION           circuit.name               1 CURRENT
CB AT                 circuit.mcb_a              1 CURRENT
WIRE SIZE             circuit.wire_mm2 (partial)  1 CURRENT
category subtotals    derive from circuit.type   1 CURRENT
demand load           electrical.total_demand_w  1 CURRENT
NO POLE               not in output              2 PRODUCT-FIX
CB TYPE               not in output              2 PRODUCT-FIX (default MCB)
IC >=                 not in output              2 PRODUCT-FIX
WIRE TYPE             not in output              2 PRODUCT-FIX (default THW)
CONDUIT SIZE/TYPE     not in output              2 PRODUCT-FIX
CONNECTED LOAD VA     power_w (PF=1 approx)      2 PRODUCT-FIX
feeder cable          not in output              2 PRODUCT-FIX
PHASE (L1/L2/L3)      not split                  2 PRODUCT-FIX
phase balance         not computed               2 PRODUCT-FIX

HONEST IMPLEMENTATION (the phase split นายท่าน wants):
   STEP 1 (service determination):
      total_demand_w > threshold → recommend 3φ, else 1φ.
      This is derivable from existing total_demand_w. TIER 2.

   STEP 2 (pole/IC/conduit/wire-type/VA):
      Add to the electrical calculator as DERIVED defaults with rationale:
      - pole: 1 for 1φ branch, 3 for 3φ load (rule-based)
      - CB type: MCB default, MCCB above threshold (rule-based)
      - IC: standard 6kA/10kA by panel position (rule-based default, documented)
      - wire type: THW default (standard)
      - conduit: sized from wire bundle (standard table)
      - VA: power_w / assumed PF (state PF assumption)
      These are STANDARD ENGINEERING DEFAULTS, derivable, documented —
      NOT invented data. Each carries a rationale note.

   STEP 3 (phase assignment + balance, 3φ only):
      Distribute circuits across L1/L2/L3, balance within 10-15%.
      Algorithmic, derivable from circuit loads. TIER 2.

   ⚠ Voltage drop: NO route length in model → stays NEEDS_CALC or @future.
     Do NOT fake a VD number (R5). Document it as a known gap.

   VERDICT: E2 phase split is achievable as PRODUCT-FIX. Add the derived
   fields to the calculator (with documented rationale), then render the
   panel-grade schedule with phase columns + balance. VD stays @future.

TEST GATE:
   @current: 8 base columns, real values per circuit.
   @product-fix: pole/IC/conduit/VA columns present (with rationale notes),
             phase column when 3φ, balance section when 3φ, service-type stated.
   @future: voltage drop (needs route model).
```

### 6.3 E3 — Lighting RCP (missing generator + placement data)

```
OVERALL TIER: 3 FUTURE

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Fixture count per room       1 per room (derivable)       1 CURRENT (count)
Fixture schedule (type/W)    catalog defaults             1 CURRENT
Ceiling grid layout          NO ceiling model             3 FUTURE
Fixture PLACEMENT            NO placement model           3 FUTURE
Switch placement + wiring    NO placement model           3 FUTURE

HONEST IMPLEMENTATION:
   A lighting SCHEDULE (count + type per room) is TIER 1.
   A reflected ceiling PLAN (positioned fixtures + switching) is TIER 3.

   VERDICT: a lighting fixture COUNT/SCHEDULE could ship (TIER 1), but the
   RCP DRAWING needs placement = @future. Since E3 is defined as a PLAN,
   it's @future. (Optionally ship a lighting schedule as interim.)

TEST GATE: @future for the plan; optional @current lighting count schedule.
```

### 6.4 E4 — Receptacle Plan (missing generator + placement data)

```
OVERALL TIER: 3 FUTURE

Same logic as E3. Outlet COUNT per room (code minimum) is derivable (TIER 1),
but POSITIONED receptacle plan needs device placement = TIER 3.

GFCI-in-wet-area rule: derivable (bathroom/kitchen need GFCI) for the schedule,
but PLACEMENT is @future.

VERDICT: @future for the plan. Optional outlet-count schedule as interim.

TEST GATE: @future for the plan.
```

### 6.5 E5 — AutoLISP (AUTOLISP)

```
OVERALL TIER: 1 CURRENT (inherits A1 simplification)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Room drawing commands        rooms[]                      1 CURRENT
Correct layers               BIM Convention §03           1 CURRENT
Dimensions in script         derivable from rooms          1 CURRENT
Block insertions (openings)  inherits A1 FUTURE limit      3 FUTURE

HONEST IMPLEMENTATION:
   E5 produces the same room-box drawing as A1. As A1 improves (dimensions,
   schematic openings), E5 inherits. Opening placement stays @future like A1.

TEST GATE:
   @current: script compiles, correct layers, dimensions present, audit header.
```

## 7. Sanitary (S1-S3)

### 7.1 S1 — Pipe Layout (PIPE-LAYOUT) ← the deepening

```
OVERALL TIER: 1 CURRENT (schematic) + 3 FUTURE (routed geometry)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Fixture list                 sanitary.wsfu / fixtures     1 CURRENT
Pipe diameters (sizing)      sanitary calc (derivable)    1 CURRENT
Cold/hot/drain/vent systems  schematic by fixture type    1 CURRENT (schematic)
Riser diagram (schematic)    floor stack + fixtures       2 PRODUCT-FIX
Slope annotations            standard 1:100               1 CURRENT (note)
ROUTED pipe geometry         NO routing model             3 FUTURE
Cleanout/valve placement     NO placement                 3 FUTURE

HONEST IMPLEMENTATION:
   The handoff says PIPE-LAYOUT is "schematic only" — no routed geometry.
   The Detail Spec wants supply/hot/drain/vent + riser.

   What's honest:
   - SCHEMATIC system diagrams (which fixtures connect to which system) = CURRENT
   - Pipe SIZING (diameters from fixture units) = CURRENT (real calc)
   - RISER diagram (vertical schematic: fixtures per floor + stacks) =
     PRODUCT-FIX (derivable from floor stack + fixture list, schematic not routed)
   - ROUTED layout (actual pipe paths on a plan) = FUTURE (needs routing model)

   VERDICT: deepen S1 with schematic system diagrams + sizing + schematic riser
   (PRODUCT-FIX). Mark routed geometry @future. This achieves the Detail Spec's
   "riser + systems" depth WITHOUT faking pipe routes.

   ⚠ Label clearly: "Schematic — pipe routing not from model (NEEDS_DATA: routing)".

TEST GATE:
   @current: fixture list, pipe sizes, system separation (cold/hot/drain/vent),
             slope notes, no mojibake.
   @product-fix: schematic riser (fixtures per floor, stack continuity).
   @future: routed pipe geometry.
```

### 7.2 S2 — Fixture Schedule (FIXTURE-SCHEDULE)

```
OVERALL TIER: 1 CURRENT

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Fixture list                 sanitary.wsfu / room fallback 1 CURRENT
WSFU/DFU per fixture         standard values              1 CURRENT
Trap/connection size         standard by fixture          1 CURRENT
Totals (for S3 sizing)       sum                          1 CURRENT

HONEST IMPLEMENTATION:
   Fully TIER 1. Enrich with WSFU/DFU columns (standard values) so S3 can
   size from it. The handoff notes "no fixture model per room yet" — use the
   room-type fallback (bathroom → WC+lavatory+shower) which is honest derivation.

TEST GATE:
   @current: fixture rows = fixture count, WSFU/DFU populated, totals, no mojibake.
```

### 7.3 S3 — Pump & Tank Calc (PUMP-CALC) ← the deepening

```
OVERALL TIER: 1 CURRENT (mostly) + 2 PRODUCT-FIX (pump head)

LOD 300 section              Source                       Tier
──────────────────────────────────────────────────────────────────
§A Demand calc               sanitary.daily_demand_l, wsfu 1 CURRENT
§B Tank sizing               sanitary.tank                1 CURRENT
§C Pump sizing               sanitary.pump_power_w        1 CURRENT
   - pump HEAD                assumed if not provided      2 PRODUCT-FIX
§D Drainage check            sanitary.dfu_total           1 CURRENT
§E Hot water                 derivable from occupants     2 PRODUCT-FIX

HONEST IMPLEMENTATION:
   Most of S3 is CURRENT (demand, tank, pump power, drainage all in sanitary).
   The handoff flags: "pump head is assumed if not provided."

   PRODUCT-FIX for pump head: compute from building height (floor_count ×
   floor_height) + friction + residual pressure. This is standard hydraulics,
   derivable from floor data — NOT invented. Document the assumptions.

   VERDICT: S3 is largely shippable (TIER 1). Make pump head a documented
   derivation (PRODUCT-FIX) instead of a silent assumption. Add hot water sizing.

   ⚠ State head assumptions explicitly (R4 — derive, don't ask; but document).

TEST GATE:
   @current: demand + tank + pump + drainage sections, formulas shown.
   @product-fix: pump head derivation documented (not silent assumption).
```

## 8. Cross-Discipline (X1-X3)

### 8.1 X1 — Project Summary (OWNER-SUMMARY)

```
OVERALL TIER: 1 CURRENT

LOD 300 (here LOD 200)       Source                       Tier
──────────────────────────────────────────────────────────────────
Project overview             spec_json                    1 CURRENT
Design summary               calc_results (all)           1 CURRENT
Document list                export registry              1 CURRENT
Cost summary                 boq_items totals             1 CURRENT
Assumptions/warnings         design_run.assumptions       1 CURRENT
Lineage                      project/run/export ids       1 CURRENT (R6)

HONEST IMPLEMENTATION:
   Fully TIER 1. The handoff says it "should separate assumptions, warnings,
   costs, lineage." That's a STRUCTURE improvement, not new data.
   Restructure into clear sections. Owner-facing (LOD 200 OK).

TEST GATE:
   @current: overview, doc list = available docs, cost total, assumptions
             section, lineage block, no mojibake.
```

### 8.2 X2 — Validation Report (missing generator)

```
OVERALL TIER: 2 PRODUCT-FIX

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Per-discipline rule results  validation engine output     2 PRODUCT-FIX
Severity taxonomy            needs defined taxonomy        2 PRODUCT-FIX
Cross-document consistency   cross-check logic            2 PRODUCT-FIX
Element count verification   per Detail Spec §3            2 PRODUCT-FIX

HONEST IMPLEMENTATION:
   The handoff says X2 needs "validation engine output and severity taxonomy."
   The data exists (calc results, BOQ, docs) but no validation ENGINE emits
   structured pass/fail yet.

   PRODUCT-FIX: build a validation engine that runs rules over calc_results +
   exports + element counts (Detail Spec §3) and emits PASS/FAIL/WARNING/INFO.
   Cross-document consistency (C1 columns = C4 footings, etc.) is the natural
   home for the Detail Spec §9 checks.

   VERDICT: X2 is PRODUCT-FIX. Build the validation engine, then the report
   renders its output. This is also where LOD 300 completeness gating lives.

TEST GATE: @needs_calc → @current: per-discipline results, severity levels,
             cross-doc checks, element-count verification.
```

### 8.3 X3 — Site Plan (missing generator + partial boundary)

```
OVERALL TIER: 2 PRODUCT-FIX (rectangular lot) + 3 FUTURE (real boundary)

LOD 300 element              Source                       Tier
──────────────────────────────────────────────────────────────────
Lot (rectangular)            spec_json.site.land_area     2 PRODUCT-FIX
Building footprint           room bounds (ground floor)   2 PRODUCT-FIX
Setbacks                     building vs lot edges        2 PRODUCT-FIX
Setback compliance           Thai code check              2 PRODUCT-FIX
Orientation                  spec_json.site.orientation   1 CURRENT
Real boundary geometry       NO survey/deed model         3 FUTURE
Utility/road context         NO context data              3 FUTURE

HONEST IMPLEMENTATION:
   The handoff (Open Decision #5) asks: real boundary or rectangular assumption?

   HONEST ANSWER for MVP: rectangular lot from land_area is acceptable IF
   clearly marked "assumed rectangular lot (NEEDS_DATA: real boundary)."
   Setback compliance can be computed against the assumed rectangle.

   PRODUCT-FIX: derive rectangular lot + position building + compute setbacks +
   check Thai code. Real boundary geometry = @future (needs deed/survey input).

   VERDICT: X3 is PRODUCT-FIX with a documented rectangular assumption.
   Setback compliance is real math on the assumed lot. Real boundary @future.

   ⚠ Mark the rectangular assumption explicitly (R5 — don't imply real survey).

TEST GATE: @needs-data → @current: rectangular lot, setbacks dimensioned,
             compliance table, orientation, "assumed lot" annotation.
```

---

# PART C — THE DB UNBLOCK

## 9. The Opening Model Migration (unblocks the FUTURE tier)

This is the single change that unblocks the most TIER 3 items.

### 9.1 What's Blocked and Why

```
The handoff's core limitation:
   "RoomElement stores element type/catalog/quantity, NOT wall-face placement."

This single gap blocks (all TIER 3):
   - A1 door/window symbols at real positions
   - A6 true wall-face sections
   - E3 lighting fixture placement
   - E4 receptacle placement
   - A2 elevation opening positions

ONE migration unblocks most of these: an Opening model.
```

### 9.2 The Proposed Opening Model

```python
# PROPOSED — src/backend/app/models/opening.py
# (this is a PRODUCT change, not a layout invention — get it approved first)

class Opening(Base):
    __tablename__ = "openings"
    __table_args__ = {"schema": "bim"}

    id: uuid
    project_id: uuid          # lineage
    room_id: uuid             # which room owns this opening
    floor_id: uuid

    opening_type: str         # "door" | "window"
    subtype: str              # "interior" | "exterior" | "main_entry"

    # PLACEMENT (the field that's currently missing)
    wall_side: str            # "north" | "south" | "east" | "west"
                              # OR relative: "shared_with_room:{uuid}"
    offset_mm: int            # distance along wall from corner
    width_mm: int
    height_mm: int
    sill_height_mm: int       # windows
    swing_direction: str      # doors: "left" | "right" | "in" | "out"

    catalog_ref: str          # type/material/hardware
    sort_order: int
```

### 9.3 What This Unblocks (TIER 3 → TIER 1)

```
After Opening model exists + is populated:

A1 doors/windows     FUTURE → CURRENT (real placement + swing + tag)
A3 door schedule     gains real per-instance IDs + locations
A4 window schedule   gains real per-instance IDs + locations
A2 elevations        FUTURE → PRODUCT-FIX (openings on faces)
A6 sections          openings visible on cut walls
E3/E4               still need device placement (separate model)

ONE migration → 4-5 documents leap from FUTURE to buildable.
```

### 9.4 How Openings Get Populated (the honest question)

```
The Opening model is empty unless something fills it. Options:

OPTION A — Rule-based auto-placement (recommended for MVP):
   A placement service derives openings from rooms:
   - every interior room: 1 door on the wall shared with circulation
   - exterior rooms: 1 window on the longest exterior wall
   - bathroom: door (700) + small high window (1500 sill)
   - main entry: 900 door on the front-orientation wall
   This is DERIVED (like AC circuits from rooms) — honest, not user-asked (R4).
   Result: LOD 300 placement that's reasonable + engineer-adjustable.

OPTION B — User/brief specifies (FUTURE):
   Brief or a UI editor sets exact positions. More accurate, more work.

VERDICT for MVP: Option A (rule-based auto-placement service).
   This is the same pattern as electrical (derive from rooms), so it fits
   the existing architecture + respects R4.
```

### 9.5 Migration Sequence

```
1. Design + approve Opening model (product decision — handoff Open Decision #4)
2. Alembic migration: create bim.openings table
3. Build placement service: derive openings from rooms (Option A)
4. Wire into design run: populate openings after materialize_brief_to_rooms()
5. Add openings to GeneratorInput (new field: openings: list[dict])
6. Update A1/A3/A4 generators to consume real openings
7. Flip tests @future → @current for opening placement
8. THEN A2/A6 become reachable
```

---

## 10. Other Product-Data Decisions

The handoff §16 lists 5 open decisions. Honest recommendation for each:

```
Decision 1: Thai MEA/PEA vs IEC/NEC electrical conventions
   → RECOMMEND: Thai MEA/PEA primary (target market), note IEC where standard.
     Resolve before E1/E2 final, as it affects symbols + ratings.

Decision 2: Voltage drop per branch route
   → RECOMMEND: @future. No route length in model. Don't fake (R5).
     Add route length to Opening/routing model later → then compute VD.

Decision 3: HVAC one AC per non-bathroom room default?
   → RECOMMEND: yes, default AC for bedroom/living/kitchen; bathroom +
     small rooms natural vent unless brief says otherwise. Derivable, R4-compliant.

Decision 4: Opening model vs RoomElement quantity-only?
   → RECOMMEND: build Opening model (§9). This is THE unblock.

Decision 5: Site plan real boundary vs rectangular?
   → RECOMMEND: rectangular for MVP (marked assumed), real boundary @future
     (needs deed/survey input).
```

---

# PART D — EXECUTION

## 11. Implementation Order

Merges the handoff §14 order with the Detail Spec depth, dependency-aware.

```
PHASE 0 — LOCK THE CONTRACT (do before any new work)
   0.1 Test: generator registry = exactly 16 current docs
   0.2 Test: every export carries lineage (project/run/export id) — R6
   0.3 Test: every current doc has parseable content evidence — R7
   → Locks current behavior so improvements don't regress it.

PHASE 1 — FIX mojibake (§12) — BEFORE any layout polish
   1.1 Find mojibake source (encoding at write or template)
   1.2 Fix at source (UTF-8 end to end)
   1.3 Add mojibake guard test on every doc
   → Per handoff §14.2: fix Thai before polishing.

PHASE 2 — HARDEN CURRENT DOCS (TIER 1, no new data)
   2.1 E2 LOAD-SCHEDULE: add derived panel fields (pole/IC/conduit/VA)
       + service determination (1φ/3φ) + phase split + balance (§6.2)
   2.2 E1 SLD: convert prose → diagram renderer (§6.1)
   2.3 A5/BOQ-*: trade grouping + trace columns + Thai labels (§4.5)
   2.4 X1 OWNER-SUMMARY: restructure (assumptions/warnings/cost/lineage) (§8.1)
   2.5 S2/S3: enrich fixture schedule + document pump head derivation (§7.2-7.3)
   2.6 A3/A4: split type-based door/window schedules from BOQ-DW (§4.3-4.4)
   → All TIER 1-2, no DB change. Biggest value-per-effort.

PHASE 3 — CIVIL DEEPENING (TIER 2, calculator work)
   3.1 Add member design to civil calculator (beam/column/slab) (§5.1)
   3.2 Persist in calc_results["civil"]["beams"/"columns"/"slabs"]
   3.3 C1 STR-CALC: render member tables (§5.1)
   3.4 C2 REBAR: cross-reference C1 members (§5.2)
   3.5 C3 LOAD-COMBOS: emit explicit U1-U6 (§5.3)
   → Fixes the discipline imbalance นายท่าน flagged.

PHASE 4 — VALIDATION ENGINE (TIER 2, unblocks X2)
   4.1 Build validation engine (rules over calc + exports + counts)
   4.2 Cross-document consistency checks (Detail Spec §9)
   4.3 X2 VALIDATION-REPORT: render engine output (§8.2)
   → Also gates LOD 300 completeness for everything else.

PHASE 5 — SITE + FOUNDATION SCHEDULES (TIER 2)
   5.1 X3 SITE-PLAN: rectangular lot + setbacks + compliance (§8.3)
   5.2 C4 FOUNDATION: schedule + soil + notes (no plan view yet) (§5.4)
   → Permit-relevant, achievable without geometry models.

PHASE 6 — OPENING MODEL (TIER 3 unblock — the big one)
   6.1 Approve + migrate Opening model (§9)
   6.2 Placement service (rule-based, §9.4 Option A)
   6.3 A1 doors/windows real placement
   6.4 A3/A4 per-instance IDs
   6.5 Flip @future → @current for placement
   → Unblocks the geometry tier.

PHASE 7 — GEOMETRY DOCS (TIER 3, after Opening model)
   7.1 A2 ELEVATIONS (massing + openings)
   7.2 A6 SECTIONS (cut + assemblies — needs assembly model too)
   7.3 A7 ROOF PLAN (needs roof model)
   7.4 E3/E4 (need device placement model)
   → Last, because they need the most product work.

DEPENDENCY SUMMARY:
   Phase 0,1 → everything
   Phase 2 → independent (do first for value)
   Phase 3 → civil calculator
   Phase 4 → needs Phase 2-3 outputs to validate
   Phase 6 → unblocks Phase 7
   Phase 7 → needs Phase 6 + more models
```

### 11.1 What to Ship for Beta (honest MVP cut)

```
SHIPPABLE FOR BETA (Phases 0-5, no geometry models):
   A1 (room-accurate + schematic openings, marked)
   A3, A4 (type-based schedules)
   A5 (proper BOQ)
   C1 (with member tables — deepened)
   C2, C3, C4 (schedule + combos, no foundation plan view)
   E1 (diagram), E2 (panel-grade + phase split), E5
   S1 (schematic systems + riser), S2, S3 (full calc)
   X1 (summary), X2 (validation), X3 (rectangular site)

= 17 of 22 documents at honest LOD 300 (tables/calcs/schematic).

@future FOR GA OR LATER (Phases 6-7, geometry):
   A1 real openings (Opening model)
   A2 elevations, A6 sections, A7 roof
   E3 lighting RCP, E4 receptacle plan (device placement)

= 5 documents need product/model work.

HONEST FRAMING for นายท่าน:
   Beta delivers complete SCHEDULES + CALCULATIONS + a room-accurate plan.
   That IS the DoD Level 2 "engineer time-saving" value — engineers get all
   the numbers + a starting plan, they place openings + draw sections.
   The geometry-heavy drawings (elevation/section/roof) come after the
   Opening + assembly models. This is a fundable, honest MVP.
```

## 12. The mojibake Fix (do this first)

```
The handoff confirms mojibake exists in current Thai output. Fix BEFORE polish.

DIAGNOSIS STEPS:
   1. Reproduce: generate a doc with Thai (e.g., BOQ-ARCH), open, inspect bytes
   2. Locate the corruption point:
      - Is spec_json Thai already corrupt in DB? (check raw DB value)
      - Or corrupted at template render? (check generator string handling)
      - Or at file write? (check encoding= on write)
   3. Common cause: a write or template step using non-UTF-8 (latin-1/cp1252)

FIX (at source, not patching output):
   - Ensure DB columns are UTF-8 (Postgres default — verify)
   - Ensure all file writes use encoding="utf-8"
   - Ensure PDF font embeds Thai (Sarabun) — tofu vs mojibake are different;
     mojibake = encoding, tofu = font
   - Ensure XLSX written with proper encoding (openpyxl handles UTF-8)
   - Ensure templates declare UTF-8

GUARD TEST (add to every doc, per Visual QA + handoff §15):
   def assert_no_mojibake(text):
       bad = ["\ufffd", "à¸", "à¹", "Ã©"]
       for p in bad:
           assert p not in text, f"mojibake found: {p}"

   Run on extracted text of every generated doc.
   Negative control: feed a known-mojibake sample → test MUST fail (R1).

⚠ Do not "fix" mojibake by stripping non-ASCII (that deletes Thai).
  Fix the ENCODING so Thai renders correctly.
```

## 13. Test Strategy per Tier

```
TIER 1 (CURRENT):
   Full parse-based tests, marked @current.
   Per handoff §15: PDF (text/pages/size/title/audit/no-mojibake),
   XLSX (sheets/headers/formulas/totals/source), DXF (entities/layers/metadata).
   Must PASS on real generation, not magic bytes (R7).

TIER 2 (PRODUCT-FIX):
   Before calc lands: test asserts NEEDS_CALC marker present (honest gap shown).
   After calc lands: flip to @current full assertions.
   Example: E2 phase column test is @needs_calc until calculator emits phase,
   then @current asserting L1/L2/L3 + balance.

TIER 3 (FUTURE):
   @future (skipped) for unsupported parts.
   Test asserts the NEEDS_DATA marker IS present (so we don't silently fake).
   Example: A1 opening-placement test is @future; but a test DOES verify the
   "schematic openings" annotation is present (proves we're honest about it).

NEGATIVE CONTROLS (handoff §15 — all must FAIL correctly):
   - fake citation source → fail
   - missing ZIP export → fail
   - wrong-user download → fail
   - missing export_id lineage → fail
   - corrupt PDF/XLSX/DXF/ZIP → fail
   - mojibake sample → fail
   - a doc claiming model-derived placement when it's schematic → fail

CROSS-DOCUMENT (Detail Spec §9, lives in X2):
   - C1 columns = C4 footings
   - C1 beams ⊆ C2 rebar members
   - E1 circuits = E2 schedule rows
   - S1 fixtures = S2 schedule
   - A1 room count = X1 summary count
```

## 14. Definition of Done per Document

```
A document is DONE when:
☐ Tier correctly assigned (CURRENT/PRODUCT-FIX/FUTURE)
☐ All CURRENT data rendered at LOD 300 depth (per Detail Spec)
☐ All PRODUCT-FIX fields either implemented (calc landed) or marked NEEDS_CALC
☐ All FUTURE parts marked NEEDS_DATA with unblock condition stated
☐ Lineage present: project_id, design_run_id, export_id, doc_code (R6)
☐ No mojibake (guard test passes)
☐ Parse-based test passes (@current parts) — not magic bytes (R7)
☐ NEEDS_DATA/NEEDS_CALC parts have @future/@needs_calc tests
☐ Negative controls fail correctly
☐ No faked field, no fake placement, no fake number (R3, R4, R5)
☐ Audit text includes export_id when present

THE GOLDEN TEST (per handoff intent):
   "Could an engineer review this and trust it?"
   - CURRENT parts: yes, backed by real data + tests
   - PRODUCT-FIX parts: yes once calc lands (documented derivation)
   - FUTURE parts: clearly marked PRELIMINARY/NEEDS_DATA — engineer knows
   Never: a part that LOOKS done but is faked.
```

## 15. Glossary

| Term | Meaning |
|---|---|
| **TIER 1 CURRENT** | Data exists in GeneratorInput/calc → build now |
| **TIER 2 PRODUCT-FIX** | Derivable but needs a calc field added first |
| **TIER 3 FUTURE** | Needs DB/model change (e.g., Opening model) |
| **NEEDS_DATA** | Marker: data not in product, with unblock condition |
| **NEEDS_CALC** | Marker: derivable but calculator must compute it |
| **Opening model** | Proposed DB table for door/window wall placement (§9) |
| **GeneratorInput** | The dataclass every generator receives (§3) |
| **calc_results** | Per-discipline calculation outputs (§3.2) |
| **lineage** | project_id + design_run_id + export_id + doc_code (R6) |
| **schematic** | Approximate (e.g., openings by rule), clearly marked |
| **placement** | Exact wall-face position (the TIER 3 problem) |
| **member design** | Beam/column/slab sizing tables (C1 deepening) |
| **phase split** | 1φ/3φ determination + L1/L2/L3 balance (E2) |
| **parse-based test** | Opens artifact + asserts content (not magic bytes) |
| **negative control** | A test that must FAIL (proves the test works) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-22 | Omnia + นายท่าน | Bridge guide: LOD 300 spec ↔ real GeneratorInput |

---

## End of Implementation Guide

```
This guide bridges the dream (LOD 300, 22 docs) to the reality
(16 generators, real GeneratorInput) through HONEST TIERING.

The honest truth it delivers:
   - Most LOD 300 DEPTH (schedules, calcs, member tables, phase split) is
     TIER 1-2 → achievable on the current pipeline without faking.
   - The geometry/PLACEMENT (openings, sections, roof) is TIER 3 → needs the
     Opening model + assembly/roof models.
   - ONE migration (Opening model, §9) unblocks the most TIER 3 documents.

The path:
   Phase 0-1: lock contract + fix mojibake
   Phase 2-5: harden current docs + deepen civil + validation + schedules
              → 17/22 docs at honest LOD 300 → fundable Beta
   Phase 6-7: Opening model → geometry docs → GA

The 7 Non-Negotiable Rules win over the spec everywhere:
   no fake fields, no fake placement, no fake numbers, lineage always,
   parse-based evidence always, NEEDS_DATA over pretending.

A document an engineer can trust > a document that looks complete.
Ship what's real. Defer what's not. Never fake.
```

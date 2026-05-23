# SCAFFOLD — Document Detail Specification (LOD 300)

**Document:** `SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
**Created:** 2026-05-20
**Status:** LOCKED v1.0
**Audience:** AI agent implementing generators + Engineer-of-Record reviewing + Test author
**Depends on:** DoD v1.1, BIM Convention, Document Catalog, Layout Spec
**Target:** LOD 300 (Construction Documents) — balanced across all 4 disciplines
**Scope:** All 22 documents — depth defined, NOT new document count

---

## ⚠️ Why This Document Exists (read first)

```
นายท่าน identified TWO critical gaps no prior doc addressed:

GAP 1: "ความละเอียดไม่เคยกำหนด"
   We said WHAT documents exist + WHAT goes in + HOW to draw.
   We NEVER said HOW DETAILED each must be to be "construction-ready."

GAP 2: "Discipline ไม่สมดุล" (Electrical deep, Civil/Sanitary shallow)
   Electrical inherited depth from Mozart (SLD, panel schedule, load calc).
   Civil/Sanitary got only "Drawing + BOQ + one Calc file."
   An engineer reviewing C1 would reject: "where's the beam detail?
   column schedule? This is one file dumping everything."

THIS DOCUMENT FIXES BOTH by defining LOD 300 depth per document,
balancing disciplines through DEPTH (richer content per file),
NOT through COUNT (no scope explosion to 33 docs).

The lock: 22 documents, each at LOD 300, balanced.
```

---

## Table of Contents

```
PART 1 (this file)
0. The LOD Model Explained
1. Universal LOD 300 Requirements (every document)
2. The Balance Principle (depth not count)
3. Element Count Contract (countable minimums)
4. Architecture Documents Detail (A1-A7)
5. Civil/Structural Documents Detail (C1-C4) ← DEEPENED

PART 2 (separate file: _PART2)
6. Electrical Documents Detail (E1-E5) ← E2 split 1φ/3φ
7. Sanitary Documents Detail (S1-S3) ← DEEPENED
8. Cross-Discipline Documents Detail (X1-X3)
9. Semantic Test Mapping
10. Acceptance Criteria
11. Glossary
```

---

## 0. The LOD Model Explained

### 0.1 What LOD Means (for นายท่าน)

```
LOD = Level of Development (ระดับความละเอียด/ความสมบูรณ์)
International BIM standard. Defines how "real" the information is.

LOD 100 — CONCEPT
   "A box that's roughly house-shaped"
   Just massing. No real dimensions. Idea stage.

LOD 200 — DESIGN
   "Rooms with approximate sizes, generic walls/doors"
   Design intent. Sizes approximate. Not buildable yet.
   ← Where SCAFFOLD generators are NOW

LOD 300 — CONSTRUCTION DOCUMENTS  ← OUR TARGET
   "Precise dimensions, real materials, fixtures, annotations,
    everything a builder needs to actually build"
   Specific. Dimensioned. Buildable. Engineer can sign.
   ← Where SCAFFOLD MVP MUST reach (per DoD Level 2)

LOD 350 — COORDINATION
   "LOD 300 + how systems connect (clash detection)"
   ← Level 3 roadmap

LOD 400 — FABRICATION
   "Shop drawings, exact fabrication detail"
   ← Out of scope (DoD §5 hard out)
```

### 0.2 The LOD 200 → 300 Gap (what we must add)

```
A floor plan at LOD 200 (current):
   ┌──────────────────┐
   │  Bedroom         │
   │  16 m²           │
   │                  │
   └──────────────────┘
   (room rectangle + label + area)

The SAME floor plan at LOD 300 (target):
   ┌─── 4000 ──────────┐  ← dimension string (overall)
   │←1000→│←─2000──→│   │  ← dimension string (openings)
   │  ┌──┐            │   │
   │  │D1│  Bedroom   │   │  ← door + tag + swing
   │  └──┘  16.0 m²   ▢   │  ← window + tag
   │        FFL+0.00  │   │  ← floor level
   │  [bed]  [wardrobe]   │  ← fixtures/furniture (schematic)
   └──────────────────────┘
   + legend + north + scale bar + section markers + wall hatch

LOD 300 = LOD 200 + dimension strings + fixtures + levels +
          door/window tags + annotations + legend + hatching
```

### 0.3 Per-Document LOD Targets

```
NOT every document needs LOD 300 geometry. Some are tables/reports.

Document type        LOD target          Why
─────────────────────────────────────────────────────────────
Floor plans (A1)     LOD 300 (drawing)   builder builds from this
Elevations (A2)      LOD 300             facade construction
Sections (A6)        LOD 300             critical for engineer
Roof Plan (A7)       LOD 300             roof construction
Site Plan (X3)       LOD 300             permit + siting
Foundation (C4)      LOD 300             safety-critical
Structural Calc (C1) LOD 300 (data)      complete calc + member tables
SLD (E1)             LOD 300 (diagram)   electrical install
Pipe Layout (S1)     LOD 300 (drawing)   plumbing install
Schedules (A3,A4,    LOD 300 (table)     complete tabular data
  A5,C2,E2,S2)       = every row filled, no placeholders
Reports (X1)         LOD 200 (summary)   owner overview (less detail OK)
Validation (X2)      LOD 300 (data)      complete rule outcomes
AutoLISP (E5)        LOD 300 (script)    must produce LOD 300 drawing
Load Combos (C3)     LOD 300 (data)      all combinations shown
Pump Calc (S3)       LOD 300 (data)      complete sizing calc
RCP/Receptacle       LOD 300 (drawing)   electrical install
  (E3,E4)
```

---

## 1. Universal LOD 300 Requirements

Every drawing-type document MUST have these (the "construction-ready" baseline).

### 1.1 Universal Drawing Elements (every PDF/DXF drawing)

```
☐ Title block (project, sheet #, title, scale, date, audit tag)
☐ North arrow (for plans)
☐ Scale bar
☐ Drawing scale label (1:50, 1:100)
☐ Legend (symbols + line types used on this sheet)
☐ Dimension strings (where applicable — see §1.2)
☐ Levels/elevations marked (FFL, etc. where applicable)
☐ Reference markers (section/detail callouts where applicable)
☐ General notes block
☐ Revision marker
☐ All text English-first (per L3), Thai labels where UX needs
```

### 1.2 Dimension String Requirements (LOD 300 core)

```
Per professional standard, dimensions run OUTSIDE → INSIDE in chains:

CHAIN 1 (outermost):  overall building width + length
CHAIN 2:              grid-to-grid / structural bay
CHAIN 3:              wall face to opening centerline
CHAIN 4 (innermost):  individual opening widths + room dimensions

Every floor plan MUST have at minimum:
   - 1 overall dimension (each direction) = 2 minimum
   - Opening dimensions for every door + window
   - Room dimensions (W × L) inside each room

Dimension line style:
   - Lighter weight than walls
   - Offset from object (not touching)
   - Hash marks / arrows at extension line crossings
   - Measured exterior-face or centerline (state which in notes)
```

### 1.3 Universal Schedule Requirements (every XLSX)

```
A LOD 300 schedule = COMPLETE tabular data, no placeholders.

☐ Every row fully populated (no blank/TBD cells in data)
☐ Header row clearly distinguished
☐ ID/tag column (unique per row)
☐ Quantity column where applicable (real numbers, not 0)
☐ Unit column
☐ Total/summary row where applicable
☐ Source/reference column (where price/spec comes from)
☐ Metadata sheet (audit tag)
☐ NO mojibake in any cell

A schedule with "TBD" or "0" in critical cells = NOT LOD 300.
```

### 1.4 Universal Calculation Requirements (every calc PDF)

```
A LOD 300 calculation = COMPLETE, traceable, engineer-checkable.

☐ Input assumptions stated (loads, materials, soil, etc.)
☐ Code references cited (วสท., ACI, TIS, IEC)
☐ Formula shown (not just result)
☐ Step-by-step derivation
☐ Result tables (per member / per circuit / per fixture)
☐ Worst-case identified
☐ Engineer signoff placeholder
☐ Units consistent + stated
☐ Cross-references to related drawings

A calc that shows only final numbers without derivation = NOT LOD 300.
```

---

## 2. The Balance Principle

### 2.1 The Problem We're Solving

```
BEFORE (unbalanced):
   Electrical:  SLD + panel schedule + load calc + lighting + receptacle
                = deep (5 docs, rich content each)
   Civil:       1 calc file (everything dumped) + rebar + combos + foundation
                = shallow (calc file is a kitchen sink)
   Sanitary:    1 layout + fixture list + 1 calc
                = shallow

AFTER (balanced through DEPTH):
   Each discipline's documents reach equivalent LOD 300 richness.
   Civil C1 becomes a STRUCTURED calc with proper member tables.
   Sanitary S1 becomes a COMPLETE layout with riser + drainage.
   Electrical E2 properly SPLITS 1-phase / 3-phase.
```

### 2.2 How We Balance Without Adding Documents

```
RULE: When a discipline lacks depth, we ENRICH the existing document,
      we do NOT create a new document.

Example — Civil needs beam + column + slab detail:
   ✗ WRONG: create C5 Beam, C6 Column, C7 Slab (scope explosion → 33 docs)
   ✓ RIGHT: C1 Structural Calc gains structured sections:
              §A Materials
              §B Loads
              §C Beam Design (table: all beams, size, rebar, stirrups)
              §D Column Design (table: all columns, size, rebar)
              §E Slab Design (table: all slabs, thickness, rebar)
              §F Foundation (links to C4)
            = one file, but COMPLETE per LOD 300

This keeps 22 docs while reaching engineering completeness.
```

### 2.3 Depth Parity Target

```
Each discipline should have roughly equivalent "engineering substance":

Architecture:  geometry-rich (plans, elevations, sections, schedules)
Electrical:    diagram + calc + plans + schedules (already deep)
Civil:         calc with FULL member tables + foundation + rebar (NOW deepened)
Sanitary:      layout with riser + drainage + fixture + pump calc (NOW deepened)

No discipline is a "second-class citizen" with only Drawing + BOQ.
```

---

## 3. Element Count Contract

Countable minimums — a test can verify these numerically.

### 3.1 Why Countable

```
"Has dimensions" is vague. A test can't check "enough."
"Has ≥ 2 dimension strings per direction" is countable. A test CAN check.

This section gives NUMBERS so tests aren't subjective.
```

### 3.2 The Count Table (per document)

```
Document  Element                          Min Count
──────────────────────────────────────────────────────
A1        dimension strings (per floor)    ≥ 4 (2 overall + 2 detail)
A1        room labels                      = room count
A1        door symbols w/ swing            = door count
A1        window symbols                   = window count
A1        fixtures (wet rooms)             ≥ 1 per bathroom/kitchen
A1        north arrow                      = 1
A1        scale bar                        = 1
A1        legend entries                   ≥ 3
A1        FFL markers                      ≥ 1 per floor
A1        section markers                  ≥ 2 (for A6 cross-ref)

A2        elevations                       = 4 (N/S/E/W)
A2        FFL lines per elevation          = floor count
A2        windows shown per elevation      = windows on that face

A6        sections                         ≥ 2 (A-A, B-B)
A6        FFL labels per section           = floor count
A6        ceiling height labels            ≥ 1 per room cut
A6        wall thickness labels            ≥ 2

A7        slope arrows                     ≥ 1 per roof plane
A7        downspouts                       ≥ 2

C1        material spec entries            ≥ 2 (concrete + rebar)
C1        load types                       ≥ 3 (DL, LL, +W or E)
C1        beam table rows                  = beam count (≥ 1)
C1        column table rows                = column count (≥ 1)
C1        slab table rows                  ≥ 1
C1        formula derivations              ≥ 3

C2        rebar schedule rows              ≥ member count
C3        load combinations                = 6 (U1-U6)
C4        footing tags                     ≥ 1
C4        footing schedule rows            = unique footing types

E1        circuits in panel schedule       ≥ 4
E2        load schedule rows               ≥ circuit count
E2        phase split sections             = 2 (if 3φ) or 1 (if 1φ)
E3        light fixtures                   ≥ 1 per room
E4        receptacles                      ≥ 1 per room

S1        supply lines                     ≥ 1
S1        drainage lines                   ≥ 1
S1        vent lines                       ≥ 1
S1        pipe diameter labels             ≥ pipe segment count
S2        fixture schedule rows            = fixture count
S3        calc result entries              ≥ 3 (demand, tank, pump)

X1        document list entries            = 22
X3        setback dimensions               = 4
X3        compliance table rows            = 4
```

---

## 4. Architecture Documents Detail

### 4.1 A1 — Floor Plans (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Walls drawn as 2 face lines (per BIM Convention §08.1)
☐ Wall hatch/poché (solid fill or hatch on cut walls)
☐ Exterior wall closed loop
☐ Interior walls between all room pairs
☐ Door symbols with swing arc + tag (D1, D2...)
☐ Window symbols with tag (W1, W2...)
☐ Fixtures in wet rooms:
   - Bathroom: WC, lavatory, shower/tub
   - Kitchen: sink, counter, stove position
☐ Furniture (schematic): beds in bedrooms, sofa in living
☐ Room labels: name (EN) + area (m²) + FFL
☐ Dimension strings: 4+ per floor (overall + openings + rooms)
☐ Column grid (if structural grid exists) with bubbles
☐ Stair with UP arrow + tread lines + count
☐ Section markers (A-A, B-B) referencing A6
☐ North arrow + scale bar
☐ Legend (wall types, door/window symbols, fixtures)
☐ General notes
☐ Title block + audit tag

LOD 300 vs LOD 200 DELTA (what we add):
   + Wall hatch (was: outline only)
   + Door swing + tag (was: just opening)
   + Fixtures (was: nothing)
   + Furniture schematic (was: nothing)
   + Dimension strings (was: room size only)
   + Section markers (was: nothing)
   + Legend (was: nothing)
   + FFL per room (was: nothing)

DATA NEEDED FROM MODEL:
   - Wall.wall_type → determines hatch pattern
   - Room.kind → determines which fixtures to place
   - Door.swing, Door.tag
   - Window.tag, Window.sill_height
   - Room fixture defaults (WC at corner, lavatory by door, etc.)
```

### 4.2 A2 — Elevations (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ 4 elevations: North, South, East, West (or Front/Rear/L/R)
☐ Building outline (vertical extent, accurate height)
☐ Ground line with ground hatch below
☐ FFL lines (horizontal) at each floor, labeled
☐ Roof line/profile (matching A7 roof type)
☐ All windows on each face (position + size accurate)
☐ All doors on each face
☐ Window/door head + sill heights (consistent with A1)
☐ Material indication notes (wall finish, roof material)
☐ Overall height dimension
☐ Floor-to-floor height dimensions
☐ Title block + scale + audit tag

LOD 300 DELTA:
   + Accurate window/door positions (not schematic)
   + FFL alignment with A1/A6
   + Height dimensions
   + Material notes
```

### 4.3 A3 — Door Schedule (LOD 300 table)

```
LOD 300 = COMPLETE table, every door, every column filled:

Columns:
   ID (D1, D2...)
   Type (single/double/sliding/pocket)
   Width × Height (mm)
   Material (wood/metal/glass)
   Frame material
   Hardware (lockset type)
   Fire rating (if any)
   Location (which rooms it connects)
   Quantity
   Remarks

Every door from A1 appears. No "TBD". Counts match A1 door symbols.
```

### 4.4 A4 — Window Schedule (LOD 300 table)

```
Columns:
   ID (W1, W2...)
   Type (fixed/casement/sliding/awning)
   Width × Height (mm)
   Sill height (mm)
   Head height (mm)
   Glass type (single/double/laminated)
   Frame material
   Operation
   Location (room)
   Quantity
   Remarks

Every window from A1 appears. Counts match.
```

### 4.5 A5 — Architecture BOQ (LOD 300 table)

```
LOD 300 = complete quantities, real prices, traceable source:

Sections (CSI-like grouping):
   - Earthwork
   - Concrete (footings, columns, beams, slabs)
   - Masonry (walls)
   - Finishes (floor, wall, ceiling)
   - Doors & Windows
   - Roofing
   - Misc

Per row:
   Code, Description, Quantity, Unit, Unit Price, Total, Source

Requirements:
   ☐ Every quantity is a real number (computed from model geometry)
   ☐ Price ≠ 0 OR source explains ("no price book entry")
   ☐ Quantities traceable to A1 (wall area, floor area, etc.)
   ☐ Grand total + section subtotals
   ☐ Summary sheet
```

### 4.6 A6 — Building Sections (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Sections A-A (longitudinal) + B-B (transverse)
☐ B-B cuts through stair (always)
☐ Cut walls with hatch/poché
☐ Cut floor slabs (solid/hatched band) with thickness
☐ Visible elements beyond cut (thin line)
☐ FFL labels every floor (▽ +X.XX)
☐ Ceiling height labels per room cut (↕ 2.70m)
☐ Wall thickness annotations
☐ Floor build-up callout (slab + finish)
☐ Roof structure schematic (rafters/trusses)
☐ Foundation cross-section below ground line
☐ Ground line (hatched)
☐ Overall height dimension
☐ Vertical dimension chain
☐ Material annotations
☐ Title block + scale + audit tag

LOD 300 DELTA (this doc was MISSING entirely before):
   Whole document is new — see Catalog Addendum v2 §4.6
```

### 4.7 A7 — Roof Plan (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Roof outline (footprint + eave overhang)
☐ Roof type clear (gable/hip/flat/shed)
☐ Ridge lines
☐ Hip + valley lines (if hip roof)
☐ Eave lines
☐ Slope arrows + ratio per plane (1:3)
☐ Downspout locations (≥ 2)
☐ Gutter indication
☐ Drainage flow arrows
☐ Roof material note
☐ Solar zone (if brief flagged)
☐ Skylight (if applicable)
☐ Overhang dimension
☐ North arrow + scale + title block + audit tag
```

---

## 5. Civil/Structural Documents Detail (DEEPENED)

This is where the BIGGEST balance fix happens. Civil was shallow; now LOD 300.

### 5.1 C1 — Structural Calculation (LOD 300, RESTRUCTURED)

```
BEFORE (shallow): one file dumping material specs + some loads + summary.

AFTER (LOD 300, structured): complete engineering calc with member tables.

REQUIRED STRUCTURE:

§A — MATERIAL SPECIFICATIONS
   ☐ Concrete grade Fc' (240/280/320 ksc) with reference
   ☐ Rebar grade Fy (SD40, etc.) with TIS reference
   ☐ Concrete cover values
   ☐ Modulus of elasticity

§B — LOADING
   ☐ Dead Load calculation (slab + finishes + walls), per floor
   ☐ Live Load per occupancy (วสท. values), per room type
   ☐ Wind Load (TIS 1311, basic wind speed)
   ☐ Seismic Load (TIS 1301, Thailand zone) — if applicable
   ☐ Load summary table per floor

§C — BEAM DESIGN  ← NEW DEPTH
   ☐ Beam table: ALL beams (B1, B2, ...)
      Per beam: span, size (W×D), max moment, max shear,
                main rebar (top/bottom), stirrups (Y8@spacing)
   ☐ Sample detailed calc for critical beam
   ☐ Deflection check

§D — COLUMN DESIGN  ← NEW DEPTH
   ☐ Column table: ALL columns (C1, C2, ...)
      Per column: size, axial load, moment, main rebar, ties
   ☐ Sample calc for critical column
   ☐ Slenderness check

§E — SLAB DESIGN  ← NEW DEPTH
   ☐ Slab table: per slab panel
      Thickness, span ratio, moment, rebar (both directions)
   ☐ One-way vs two-way determination

§F — FOUNDATION SUMMARY
   ☐ Reference to C4 Foundation Plan
   ☐ Soil bearing assumption
   ☐ Footing sizing summary (detail in C4)

§G — LOAD COMBINATIONS
   ☐ Reference to C3 (or inline if brief)

ENGINEER SIGNOFF BLOCK
   ☐ Name, license (กว.), date, seal placeholder

LOD 300 DELTA:
   + Beam table (was: missing) — addresses นายท่าน's exact concern
   + Column table (was: missing)
   + Slab table (was: missing)
   + Per-member design (was: just summary)
   + Sample derivations (was: results only)
   = Now an engineer can actually CHECK + SIGN this
```

### 5.2 C2 — Rebar Schedule (LOD 300 table)

```
LOD 300 = bar-by-bar bending schedule, complete:

Columns:
   Member (B1, C1, F1, ...)
   Bar mark
   Bar size (DB10, DB12, DB16, DB20, DB25)
   Shape code (straight/L-bend/U-bend/stirrup)
   Length per bar (mm)
   Quantity
   Total length
   Unit weight (kg/m)
   Total weight (kg)

Requirements:
   ☐ Every structural member from C1 has rebar rows
   ☐ Bending shapes specified
   ☐ Total steel weight (for BOQ cross-check with BOQ-CONC)
   ☐ Bar bending shape diagrams referenced
```

### 5.3 C3 — Load Combinations (LOD 300 data)

```
LOD 300 = all combinations per code, worst-case identified:

☐ All 6 LRFD combinations (U1-U6 per ACI 318/TIS 1301):
   U1: 1.4D
   U2: 1.2D + 1.6L
   U3: 1.2D + 1.0L + 1.0W (each direction ±)
   U4: 1.2D + 1.0L + 1.0E (seismic)
   U5: 0.9D + 1.0W
   U6: 0.9D + 1.0E
☐ Per critical member: which combo governs
☐ Worst-case envelope
☐ Reference standard cited
```

### 5.4 C4 — Foundation Plan (LOD 300)

```
LOD 300 ELEMENT CHECKLIST:
☐ Foundation plan view (all footings)
☐ Footing tags (F1, F2...) at each column
☐ Footing sizes labeled
☐ Footing schedule table (Tag/Size/Depth/Rebar/Qty)
☐ Grade beams between footings (size + rebar)
☐ Column position markers (× at footing center)
☐ Structural grid (matching A1)
☐ Foundation depth callout
☐ Footing cross-section detail (≥ 1 per footing type) ← LOD 300 depth
☐ Soil assumption block (type + bearing capacity)
☐ Pile schedule (if pile foundation)
☐ Engineer notes (supervision, cover, lap length)
☐ North arrow + scale + title block + audit tag

LOD 300 DELTA:
   + Footing cross-section detail (was: plan only)
   + Grade beam rebar (was: missing)
   + Pile schedule option (was: missing)
```

---

## END OF PART 1

```
Part 1 covers: LOD model, universal requirements, balance principle,
element count contract, Architecture (A1-A7), Civil (C1-C4 deepened).

Part 2 covers: Electrical (E1-E5, E2 phase split), Sanitary (S1-S3 deepened),
Cross-Discipline (X1-X3), semantic test mapping, acceptance criteria.

→ Continue in SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md
```

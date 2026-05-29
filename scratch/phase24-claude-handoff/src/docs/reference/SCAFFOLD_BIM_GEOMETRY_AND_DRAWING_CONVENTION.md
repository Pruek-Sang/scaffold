# SCAFFOLD — BIM Geometry and Drawing Convention

**Document:** `SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md`
**Created:** 2026-05-20
**Author:** Omnia (Head Maid)
**Status:** LOCKED v1.0 — from scratch foundation
**Audience:** AI agent implementing generators + Engineer reviewing output
**Scope:** Architecture + Electrical + Civil + Sanitary (per DoD Lock 2)
**Target Level:** Level 2 (Engineer Time-Saving) per DoD Lock 1
**Aligned with:** AIA CAD Layer Guidelines 2nd Ed + ISO 13567 + วสท. + TIS

---

## Table of Contents

```
00. How to Use This Document
01. Coordinate System & Units
02. Precision & Snapping Rules
03. Layer Naming Convention
04. Color & Linetype Standard
05. Text Style & Size by Scale
06. Dimensioning Conventions
07. BIM Data Model
08. Geometric Construction Rules
09. Discipline-Specific Conventions
10. Title Block, North Arrow, Scale Bar
11. Drawing Layout (Paper Space)
12. Symbol Library Reference
13. Cross-References (Standards)
14. Acceptance Criteria
15. Glossary
```

---

## 00. How to Use This Document

### 00.1 Who Reads This

```
1. AI agent implementing a generator
   → Look up the convention before writing code
   → Cite section number in code comments
   → Test against §14 acceptance criteria

2. Engineer reviewing output
   → Open the DXF/PDF
   → Compare against §08-09 conventions
   → Flag discrepancies with section reference

3. Test author
   → Use §14 to write assertions
   → Use §03 to assert layer presence
   → Use §07 to assert data model correctness
```

### 00.2 How to Look Things Up

```
"What thickness should an exterior wall be?"     → §08.1
"What color is the wall layer?"                  → §04
"How do I name a layer for Electrical lighting?" → §03 + §09.2
"What text size do I use at 1:50 scale?"         → §05
"How do dimensions get placed?"                  → §06
"How do I represent a door?"                     → §08.3 + §12
"What goes in the title block?"                  → §10
```

### 00.3 The Locking Rule

```
This document is LOCKED. To change a convention:
1. Open a proposal PR with rationale
2. Tag affected disciplines
3. Get Engineer-of-Record approval
4. Update revision history (end of doc)

You may NOT change a convention because:
- "It looks better the other way"
- "Customer X prefers..."
- "It's easier to implement..."

Conventions are conventions because they're agreed.
Change requires the same effort as the original agreement.
```

### 00.4 The Default Rule

```
If something is not in this document:
1. Check §13 cross-references (AIA / ISO / วสท.)
2. If still not covered → ask Engineer-of-Record
3. Engineer-of-Record decision → adds new convention here

NEVER let an AI agent invent a convention silently.
EVERY convention must be in writing before code uses it.
```

---

## 01. Coordinate System & Units

### 01.1 Unit System

```
Master unit:         millimeter (mm)
Drawing unit code:   $INSUNITS = 4 (DXF group code)
Display:             always whole mm for dimensions ≥ 100 mm
                     1 decimal for dimensions 10-99 mm
                     0.1 mm for fine joinery (out of scope; Level 3)

NEVER mix units in a single drawing.
NEVER use inches, feet, or yards. SCAFFOLD is metric-only.

Area display:        m² for rooms (e.g., 24.5 m²)
                     mm² for cross-sections (e.g., 1500 mm²)
Volume display:      m³ for tanks (e.g., 2.5 m³)
                     L (liters) acceptable as parallel display

Currency:            THB only. Format with comma thousands separator.
                     e.g., 2,500,000 THB
```

### 01.2 World Coordinate System (WCS)

```
Origin (0, 0, 0):    Bottom-left corner of building footprint
                     OR architect's chosen origin marker (e.g., column A1)
                     
                     RULE: origin must be inside or adjacent to building.
                     RULE: origin must be documented in title block notes.

X axis:              Increases EAST  (right on plan)
Y axis:              Increases NORTH (up on plan)
Z axis:              Increases UP    (above ground)

Building rotation:   By default, building is axis-aligned with WCS.
                     Front facade faces +Y direction (NORTH) by default.
                     
                     If brief says "east-facing", the building's front facade
                     should rotate to +X, OR (preferred) keep building axis-aligned
                     and place North Arrow rotated to indicate actual orientation.
                     
                     RECOMMENDED: keep WCS axis-aligned; rotate North Arrow only.
                     This makes dimensions readable on plan.
```

### 01.3 Floor Level Convention

```
Ground Floor:         Z = 0 (top of ground floor slab = 0)
Each floor up:        Z = previous level + floor-to-floor height
Default F2F height:   3,200 mm (residential typical)
Default FFL note:     FFL +0.00 (Ground), FFL +3.20 (Floor 2), etc.

Floor element naming:
   Floor 1 (Ground):  z_top = 0
                      z_bottom (slab base) = -150 (slab thickness)
   Floor 2:           z_top = 3200
                      z_bottom = 3050
   Floor 3:           z_top = 6400
                      z_bottom = 6250

Stair landings:       midpoint between two floor z-levels (default)
Roof:                 z_top = highest floor + clear ceiling + roof structure
```

### 01.4 Drawing Sheet Coordinate

```
Paper space coordinates (separate from model space):
   Origin = bottom-left of sheet
   Units = same as model space (mm)
   
Sheet sizes supported:
   A4: 297 × 210 mm   (used for small details)
   A3: 420 × 297 mm   (default for residential drawings)
   A1: 841 × 594 mm   (large floor plans)
   A0: 1189 × 841 mm  (only if explicitly requested)

Margin:             10 mm from sheet edge
Title block region: bottom-right 180 × 80 mm (A3) or scale up
Drawing area:       remaining space
```

---

## 02. Precision & Snapping Rules

### 02.1 Snap Grid

```
Coarse snap:         100 mm (room layout, wall placement)
Medium snap:         50 mm  (door/window positioning)
Fine snap:           10 mm  (small features, openings)
Free placement:      only allowed for text, dimensions, leaders

Every vertex must snap to one of the three above.
NEVER place a vertex at a non-snapped coordinate (e.g., 437.6 mm).

If brief value is non-snappable:
   "land 49.7 sq.wah" → round to nearest 1 sq.wah → 50 sq.wah
   Document the rounding in assumptions (per Wave 2 of refactor).
```

### 02.2 Coordinate Precision in DXF

```
DXF group code 10/20/30 (XYZ):  write with up to 6 decimal places
                                 but values should round to snap grid
                                 e.g., 4000.000000 not 4000.123456

Tolerance for "equal" points:    1 mm
   Two vertices closer than 1 mm = same point (must merge)
   
Tolerance for "on line":         1 mm perpendicular distance
   A vertex within 1 mm of an existing wall = snap to that wall
```

### 02.3 Angle Precision

```
Default angles:                  0°, 90°, 180°, 270° (orthogonal)
Permitted angles:                0°, 22.5°, 30°, 45°, 60°, 67.5°, 90°
                                 and their reflections
Free angles:                     NOT permitted for walls in MVP
                                 (allowed for stair flights only)

Angle expressed in:              degrees, CCW from +X axis (standard math)
                                 e.g., North-pointing arrow at 90°
                                 East-pointing arrow at 0°

NEVER use radians in stored data (allowed in computation only).
```

### 02.4 Rounding Rules

```
When converting brief → spec → coordinates:

User said "50 sq.wah":
   1 sq.wah = 4 m² (Thai standard)
   50 × 4 = 200 m²
   Build a rectangular lot: e.g., 14 m × 14.3 m = 200.2 m²
                            OR  10 m × 20 m = 200 m²
   Pick the most rectangular shape that yields ≥ 200 m² actual.
   Snap dimensions to 100 mm grid: e.g., 10000 × 20000 mm.

User said "house budget 2.5M":
   Budget propagates to BOQ totals.
   Round costs to nearest 100 THB in BOQ display.

User said "3 bedrooms":
   Integer; no rounding needed.
```

---

## 03. Layer Naming Convention

### 03.1 Master Convention (AIA / ISO 13567 hybrid)

```
Format:    {Discipline}-{Element}-{Modifier}

Where:
  Discipline:  A, E, C, S, X  (1 letter)
              A = Architecture
              E = Electrical
              C = Civil/Structural
              S = Sanitary/Plumbing
              X = Cross-discipline / coordination

  Element:    UPPERCASE descriptive name (3-6 chars typical)
              examples: WALL, DOOR, GRID, DIMS, TEXT

  Modifier:   optional, UPPERCASE, descriptive
              examples: EXIST (existing), NEW, DEMO (demolition)

Examples:
  A-WALL              Architecture: walls
  A-WALL-EXIST        Architecture: existing walls (renovation)
  A-DOOR              Architecture: doors
  A-DIMS              Architecture: dimensions
  E-LITE              Electrical: lighting fixtures
  E-POWR              Electrical: power receptacles
  C-BEAM              Civil: beams
  S-WATR-SUPP         Sanitary: water supply

Layer 0 (default):    NEVER use for geometry; only for block construction
Layer DEFPOINTS:      reserved by AutoCAD; do not draw on
```

### 03.2 Architecture Layers

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `A-WALL` | All walls (exterior + interior) | 7 (white/black) | CONTINUOUS |
| `A-WALL-EXIST` | Existing walls in renovation | 8 (gray) | CONTINUOUS |
| `A-WALL-DEMO` | Walls to demolish | 1 (red) | DASHED |
| `A-DOOR` | Door blocks + swing arcs | 4 (cyan) | CONTINUOUS |
| `A-WINDOW` | Window blocks | 4 (cyan) | CONTINUOUS |
| `A-OPENING` | Openings without door/window | 6 (magenta) | CONTINUOUS |
| `A-ROOM-AREA` | Room boundary polygon (closed) | 252 (light gray) | CONTINUOUS |
| `A-ROOM-NAME` | Room name text + area text | 7 | n/a (text) |
| `A-TEXT` | General architectural text | 7 | n/a |
| `A-DIMS` | Dimensions | 3 (green) | CONTINUOUS |
| `A-GRID` | Column grid lines + labels | 4 | CENTER |
| `A-GRID-IDEN` | Grid bubble + letter/number | 4 | CONTINUOUS |
| `A-NORTH` | North arrow + label | 7 | CONTINUOUS |
| `A-TITLE` | Title block + sheet metadata | 7 | CONTINUOUS |
| `A-SECT-MARK` | Section marker symbols | 6 | CONTINUOUS |
| `A-FURN` | Furniture (schematic only, MVP) | 8 | CONTINUOUS |
| `A-STAR` | Stairs + railings | 7 | CONTINUOUS |
| `A-FLOR-LEVL` | Floor level marker (FFL) | 7 | n/a |
| `A-ROOF` | Roof outline + slope arrows | 7 | DASHED |
| `A-ANNO-NOTE` | Annotations + general notes | 7 | n/a |

### 03.3 Electrical Layers

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `E-LITE` | Lighting fixtures + symbols | 2 (yellow) | CONTINUOUS |
| `E-LITE-CIRC` | Lighting circuit lines | 2 | CONTINUOUS |
| `E-LITE-SWIT` | Light switches | 2 | CONTINUOUS |
| `E-POWR` | Power receptacles (outlets) | 5 (blue) | CONTINUOUS |
| `E-POWR-CIRC` | Power circuit lines | 5 | CONTINUOUS |
| `E-PANL` | Distribution panel symbols | 6 (magenta) | CONTINUOUS |
| `E-COMM` | Communication (TV, internet, phone) | 3 (green) | CONTINUOUS |
| `E-FIRE` | Fire alarm + smoke detector | 1 (red) | CONTINUOUS |
| `E-GROD` | Grounding system | 6 | CONTINUOUS |
| `E-EVCH` | EV charging | 4 | CONTINUOUS |
| `E-SOLR` | Solar PV system | 2 | CONTINUOUS |
| `E-TEXT` | Electrical annotations | 7 | n/a |
| `E-DIMS` | Electrical-specific dimensions | 2 | CONTINUOUS |

### 03.4 Civil/Structural Layers

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `C-COLM` | Columns | 7 | CONTINUOUS |
| `C-COLM-RBAR` | Column rebar (detail) | 1 | CONTINUOUS |
| `C-BEAM` | Beams (plan view) | 7 | DASHED |
| `C-BEAM-RBAR` | Beam rebar (detail) | 1 | CONTINUOUS |
| `C-SLAB` | Slab outline | 7 | CONTINUOUS |
| `C-SLAB-RBAR` | Slab reinforcement | 1 | CONTINUOUS |
| `C-FOUN` | Foundations | 7 | CONTINUOUS |
| `C-FOUN-RBAR` | Foundation rebar | 1 | CONTINUOUS |
| `C-WALL-RBAR` | Bearing wall rebar | 1 | CONTINUOUS |
| `C-GRID` | Structural grid | 4 | CENTER |
| `C-TEXT` | Structural annotations | 7 | n/a |
| `C-DIMS` | Structural dimensions | 3 | CONTINUOUS |
| `C-NOTE-LOAD` | Load notes | 3 | n/a |

### 03.5 Sanitary/Plumbing Layers

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `S-WATR-SUPP` | Cold water supply | 5 | CONTINUOUS |
| `S-WATR-HOT` | Hot water supply | 1 | CONTINUOUS |
| `S-WATR-RETN` | Hot water return | 6 | CONTINUOUS |
| `S-DRAN` | Drainage (waste) | 6 | DASHED |
| `S-DRAN-VENT` | Vent stack | 3 | CENTER |
| `S-STOR` | Stormwater | 4 | DASHED |
| `S-FIXT` | Fixtures (WC, sink, etc.) | 7 | CONTINUOUS |
| `S-PUMP` | Pump symbols | 2 | CONTINUOUS |
| `S-TANK` | Tank symbols | 2 | CONTINUOUS |
| `S-TEXT` | Sanitary annotations | 7 | n/a |
| `S-DIMS` | Sanitary-specific dimensions | 3 | CONTINUOUS |

### 03.6 Cross-Discipline Layers

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `X-TITL-BLOK` | Title block frame | 7 | CONTINUOUS |
| `X-TITL-LOGO` | Logo region | 7 | CONTINUOUS |
| `X-TITL-TEXT` | Title block text | 7 | n/a |
| `X-NORT` | North arrow (shared) | 7 | CONTINUOUS |
| `X-SCAL-BAR` | Scale bar | 7 | CONTINUOUS |
| `X-REVN` | Revision cloud + tag | 1 | CONTINUOUS |
| `X-VIEW-PORT` | Paper space viewport boundary | 7 | CONTINUOUS |

### 03.7 Forbidden Layer Names

```
NEVER use:
   "0"              (AutoCAD default — block construction only)
   "DEFPOINTS"      (AutoCAD reserved)
   "TEMP"           (ambiguous; use specific layer)
   "MISC"           (ambiguous)
   "NEW1", "NEW2"   (numbered layers — use proper naming)
   "Layer1", etc.   (default AutoCAD names)
   spaces, Thai characters in layer names (per locked decision L3)
```

---

## 04. Color & Linetype Standard

### 04.1 ACI Color Reference (used in §03 tables)

```
Color #     Name            RGB                Plot Weight (mm)
─────────────────────────────────────────────────────────────
1           Red             255, 0, 0          0.50
2           Yellow          255, 255, 0        0.18
3           Green           0, 255, 0          0.25
4           Cyan            0, 255, 255        0.25
5           Blue            0, 0, 255          0.35
6           Magenta         255, 0, 255        0.35
7           White/Black     0, 0, 0 (on paper) 0.50
8           Gray (dark)     128, 128, 128      0.13
9           Gray (light)    192, 192, 192      0.13
252         Light gray      200, 200, 200      0.05
253         Lighter gray    225, 225, 225      0.05

Color number is index-based (AutoCAD Color Index = ACI).
Use ACI for layer colors. RGB only for true-color fills (rare).
```

### 04.2 Plot Weight Mapping

```
This is what controls line thickness on printed output.

Layers using color 7 (white/black): 0.50 mm (bold — walls, outlines)
Layers using color 5 (blue):         0.35 mm
Layers using color 6 (magenta):      0.35 mm
Layers using color 4 (cyan):         0.25 mm
Layers using color 3 (green):        0.25 mm
Layers using color 2 (yellow):       0.18 mm (light — secondary)
Layers using color 8/9 (gray):       0.13 mm (very light — existing/background)
Layer 252 (light gray):              0.05 mm (almost invisible — fill backgrounds)

This mapping is the CTB file convention.
Export with this CTB embedded (or as separate file).
```

### 04.3 Linetype Library

| Linetype | DXF Name | Pattern | Use Case |
|---|---|---|---|
| Continuous | CONTINUOUS | solid line | walls, visible edges |
| Dashed | DASHED | `__ __ __` | hidden lines, beams above |
| Dashed (long) | DASHED2 | `____ ____` | demolition |
| Center | CENTER | `__ . __ .` | grid lines, axes |
| Center (long) | CENTER2 | `___ . ___ .` | major axes |
| Phantom | PHANTOM | `__ . . __ . .` | clipping outlines |
| Dotted | DOT | `. . . . .` | minor reference |
| Hidden | HIDDEN | `__ __ __` | obscured edges (alias of DASHED) |

Default linetype scale (LTSCALE): **40** for 1:50 drawings, scaled inversely otherwise.

### 04.4 Color Rules per Floor Level

```
For multi-floor presentation in single drawing (e.g., elevations):
   Floor 1 (Ground):  layer color override = ACI 7 (default)
   Floor 2:           layer color override = ACI 4 (cyan)
   Floor 3:           layer color override = ACI 6 (magenta)
   Floor 4:           layer color override = ACI 2 (yellow)

This is for context only; primary plan view uses §03 default colors.
```

---

## 05. Text Style & Size by Scale

### 05.1 Text Style Definition

```
Style name:           SCAFFOLD_STD
Font:                 Sarabun (Thai-capable) at 100% width
                      Fallback: Arial Unicode MS
                      English-only sub-style: SCAFFOLD_EN (Arial)
Width factor:         1.0
Oblique angle:        0° (no slant for body)
                      15° permitted for italic emphasis (rare)

For Thai text:        always use SCAFFOLD_STD (Sarabun)
For EN dimensions:    SCAFFOLD_STD or SCAFFOLD_EN (interchangeable)
For tags + labels:    SCAFFOLD_EN preferred (per English-first lock L3)
```

### 05.2 Text Height per Scale

```
Drawing scale     Sheet text size    Model space text height (mm)
                  (printed mm)
─────────────────────────────────────────────────────────────────
1:20              3.5 mm             70 mm
1:50              3.5 mm             175 mm
1:75              3.5 mm             262.5 mm
1:100             3.5 mm             350 mm
1:200             3.5 mm             700 mm

For room name (larger):
1:50              5.0 mm             250 mm
1:100             5.0 mm             500 mm

For drawing title (largest in body):
1:50              7.0 mm             350 mm
1:100             7.0 mm             700 mm

For title block text:
Sheet title       7.0 mm sheet (paper space — no model scaling)
Project name      5.0 mm sheet
Sheet number      14.0 mm sheet (large)
Body fields       3.5 mm sheet
```

### 05.3 Text Justification Rules

```
Room name + area:         center-center (MC)
Dimension text:           middle of dimension line (DIMTAD = 0; above on horizontal)
Notes (general):          left-bottom (LL)
Section/elevation tag:    center-center inside the bubble
Grid letter/number:       center-center inside the bubble
Door/window tag:          center of opening
Leader text:              left of leader endpoint, baseline-aligned
```

### 05.4 Text Rotation Rules

```
Default:                  0° (horizontal)
Vertical dimensions:      text rotates with dimension (90° if dim is vertical)
                          OR set DIMTIH = 0 to align with dim line
Diagonal walls:           text aligned with wall direction
                          NEVER upside down (auto-flip if > 90° or < -90°)
North arrow text:         always upright regardless of arrow rotation
```

### 05.5 Thai Text Requirements

```
Sarabun font embedded:    YES (required for PDF generation)
Tone marks rendering:     must use combining characters, NFC normalized
Character spacing:        default (no tracking)
Line height (leading):    1.2× text height

If a Thai term has standard EN equivalent → use EN per L3:
   "ทิศเหนือ" → "North"
   "ห้องนอน" → "Bedroom"
   "พื้นที่" → "Area"

Thai is permitted for:
   - Room labels (always Thai per UX; e.g., "ห้องนอน" / "Bedroom" bilingual)
   - Note text that cites Thai standards (วสท. 1018-2557)
   - Owner-facing X1 Project Summary (more Thai allowed)
```

---

## 06. Dimensioning Conventions

### 06.1 Dimension Style: SCAFFOLD_DIM

```
Family:                   architectural
Arrow head:               closed filled (ARCHTICK alternative acceptable)
Arrow size:               2.5 mm at sheet (varies by scale in model space)
Extension line offset:    1.0 mm from object
Extension line extension: 2.0 mm past dimension line
Text position:            above dimension line (DIMTAD = 1)
Text gap:                 0.5 mm from dimension line
Decimal precision:        0 (whole mm) for ≥ 100 mm
                          1 for 10-99 mm
Suppress trailing zeros:  YES
Unit format:              decimal mm; no unit suffix (assumed mm)

For ≥ 1000 mm:           may display with comma thousand sep (e.g., 4,500)
                          OR meters with "m" suffix (e.g., 4.5 m)
                          PICK ONE PER DRAWING; do not mix.

Default choice:           mm with no separator for plan dimensions
                          m with "m" suffix only for site-level distances > 10 m
```

### 06.2 Dimension Placement Rules

```
First dimension line:     offset 1,000 mm from the outermost building face
                          (in model space at 1:50; scales inversely)
                          
Subsequent chains:        offset additional 800 mm each chain

Chain hierarchy (outermost → inward):
   Level 1 (farthest):  overall building width/length
   Level 2:             grid-to-grid distances
   Level 3:             opening-to-grid + wall-to-wall
   Level 4 (innermost): door/window widths

Continuous chain:         use baseline OR continued dimensioning
                          baseline = all dimensions from one origin
                          continued = each next from previous
                          DEFAULT: continued (cleaner for residential)

Avoid:                    text overlapping with other text
                          dimensions crossing geometry
                          duplicate dimensions (one number, one location)
```

### 06.3 Required Dimensions per Floor Plan

```
ALL floor plans MUST have:
   1. Overall exterior width (X direction)
   2. Overall exterior length (Y direction)
   3. Wall thickness callouts on at least 1 exterior + 1 interior wall
   4. Door width + sill height on every door
   5. Window width + sill height + head height on every window
   6. Room size dimensions (W × L) inside each room
   7. Grid spacing on column grid (if present)

OPTIONAL (Level 3):
   - Detailed offset dimensions for fixtures
   - Floor finish thickness callouts
   - Slab edge details
```

### 06.4 Dimension Text Format

```
Whole numbers:          1500
Decimal (rare):         99.5
Range (door + height):  900 × 2100  (W × H, never reversed)
Diameter:               Ø100  (with diameter symbol)
Radius:                 R500
Angle:                  45°
Slope:                  1:50 OR 2%  (pick one per discipline)
                        DEFAULT: 1:N notation for sanitary slopes

Always include leading zero for decimals < 1:
   CORRECT:    0.5
   WRONG:      .5
```

### 06.5 Special Dimension Types

```
Elevation marker (datum):
   Format:           ▽ +3.20  (triangle + sign + height in m)
   Decimal places:   2
   Reference:        FFL = Finished Floor Level

Slope marker:
   Format:           → 1:50  (arrow + ratio)
   Direction:        arrow points down-slope

Angle marker:
   Format:           ∠ 45.0°
   Decimal places:   1

Pipe slope:
   Format:           SLOPE 1:100
                     OR 1% (parallel)
   Direction:        along pipe direction with arrow
```

---

## 07. BIM Data Model

This is the canonical data model. Generators read these structures and produce DXF/PDF.

### 07.1 Room Schema

```python
class Room:
    id: UUID
    name: str                    # English (e.g., "Master Bedroom")
    name_th: Optional[str]       # Thai (e.g., "ห้องนอนใหญ่")
    kind: Literal[                # discipline-aware
        "bedroom", "bathroom", "kitchen", "living", "dining",
        "study", "storage", "laundry", "garage", "balcony",
        "corridor", "stair", "void", "outdoor", "wet_area"
    ]
    floor_level: int              # 1 = Ground; 2, 3, ...
    vertices: list[Point2D]       # polygon vertices (see §07.5)
    area_sqm: float               # m² (computed from vertices)
    perimeter_m: float            # meters (computed)
    ceiling_height_m: float       # default 2.7 (residential)
    is_habitable: bool            # for code compliance
    is_wet_area: bool             # bathroom/kitchen/laundry
    finish_floor: str             # "tile", "wood", "concrete"
    finish_wall: str              # "paint", "tile", "wallpaper"
    finish_ceiling: str           # "paint", "gypsum"
    loads: list[ElectricalLoad]   # for E2 load schedule
    fixtures: list[Fixture]       # for S2 fixture schedule
```

### 07.2 Wall Schema

```python
class Wall:
    id: UUID
    floor_level: int
    wall_type: Literal[
        "exterior_load_bearing",
        "exterior_non_load_bearing",
        "interior_load_bearing",
        "interior_partition",
        "interior_wet",          # bathroom/kitchen
        "parapet",               # roof edge
        "retaining"              # below grade
    ]
    centerline_start: Point2D    # wall centerline start
    centerline_end: Point2D      # wall centerline end
    thickness_mm: int            # see §08.1 for defaults
    height_mm: int               # default = floor ceiling height
    z_base_mm: float             # bottom of wall (= floor slab top)
    parent_rooms: list[UUID]     # 1 (exterior) or 2 (interior) rooms

# Geometry derivation:
#   centerline + thickness → produces two face lines (inner + outer)
#   Junction: walls share endpoints (within snap tolerance §02.1)
```

### 07.3 Door Schema

```python
class Door:
    id: UUID                     # e.g., "D1", "D2" displayed in schedule
    tag: str                     # short tag for schedule
    host_wall_id: UUID
    position_along_wall_mm: int  # distance from wall.centerline_start
    width_mm: int                # opening width
    height_mm: int               # opening height; default 2,100
    sill_height_mm: int          # default 0 (door starts from floor)
    swing: Literal[
        "left_in", "right_in",
        "left_out", "right_out",
        "double_in", "double_out",
        "sliding_left", "sliding_right",
        "pocket_left", "pocket_right",
        "folding",
        "fixed"                  # no swing (e.g., archway)
    ]
    material: str                # "wood", "metal", "glass"
    fire_rating: Optional[str]   # "30 min", "60 min", "120 min", or None
    rooms_connected: list[UUID]  # always 2 (or 1 for exterior door + outside)
```

### 07.4 Window Schema

```python
class Window:
    id: UUID
    tag: str                     # "W1", "W2" displayed in schedule
    host_wall_id: UUID
    position_along_wall_mm: int
    width_mm: int
    height_mm: int
    sill_height_mm: int          # default 900 (residential)
    head_height_mm: int          # = sill_height + height; default 2100
    operation: Literal[
        "fixed", "casement", "awning",
        "sliding_horizontal", "sliding_vertical",
        "double_hung", "louvre"
    ]
    glass_type: str              # "single", "double_glazed", "laminated"
    material: str                # "aluminum", "wood", "uPVC"
```

### 07.5 Point2D + Polygon Conventions

```python
@dataclass(frozen=True)
class Point2D:
    x: float                     # mm in WCS
    y: float                     # mm in WCS

# Polygon (room vertices) rules:
# 1. Vertices stored CCW (counter-clockwise) — positive area
# 2. First vertex = bottom-left corner (lowest Y, then lowest X)
# 3. Last vertex != first (no duplicate close; polygon is implicitly closed)
# 4. Minimum 3 vertices; rectangle uses 4
# 5. All vertices snapped per §02.1

Example — 4×5 m room with bottom-left at origin:
   vertices = [
       Point2D(0, 0),       # bottom-left (first vertex)
       Point2D(4000, 0),    # bottom-right
       Point2D(4000, 5000), # top-right
       Point2D(0, 5000),    # top-left
   ]
   # CCW order: yes (math convention; area is positive)
```

### 07.6 Floor Schema

```python
class Floor:
    id: UUID
    level: int                   # 1, 2, 3, ...
    name: str                    # "Ground Floor", "Floor 2"
    z_top_mm: float              # finished floor level
    z_bottom_mm: float           # slab base = z_top - slab_thickness
    slab_thickness_mm: int       # default 150
    rooms: list[UUID]            # rooms on this floor
    walls: list[UUID]            # walls on this floor
    columns: list[UUID]          # structural columns (civil layer)
    stairs: list[UUID]           # stairs leading off this floor
```

### 07.7 Stair Schema

```python
class Stair:
    id: UUID
    from_floor: int              # source floor level
    to_floor: int                # destination floor level
    stair_type: Literal[
        "straight", "l_shaped", "u_shaped", "spiral"
    ]
    tread_count: int             # number of treads
    riser_height_mm: int         # default 175 (Thai residential)
    tread_depth_mm: int          # default 280
    width_mm: int                # default 900
    handrail_height_mm: int      # default 900
    landing_count: int           # 0 for straight, 1 for L, 2 for U
    start_point: Point2D         # bottom of first step
    direction_deg: float         # bearing of first flight
```

### 07.8 Audit + Provenance (every BIM object)

```python
class BIMObjectBase:
    id: UUID
    created_at: datetime
    updated_at: datetime
    source: Literal[
        "ai",                    # AI-generated from brief
        "engineer",              # engineer override
        "manual",                # manual UI edit
        "calc_result"            # derived from calculation
    ]
    confidence: float            # 0.0-1.0
    status: Literal[
        "preliminary",           # AI default; not engineer-reviewed
        "confirmed",             # engineer-signed
        "deprecated"             # superseded
    ]
    source_spec_id: Optional[UUID]      # which ProjectSpec produced this
    source_mapping_run_id: Optional[UUID]  # which Brief turn

# Every Room, Wall, Door, Window, Floor, Stair inherits this base.
# Used by audit_tag in DXF XDATA and PDF metadata.
```

---

## 08. Geometric Construction Rules

This section answers the core question: "how do walls/rooms/doors get built?"

### 08.1 Wall Construction

#### 08.1.1 Default Wall Thicknesses

```
Wall type                          Thickness   Notes
─────────────────────────────────────────────────────────────────
exterior_load_bearing              200 mm      Thai residential standard
exterior_non_load_bearing          150 mm      light-frame exterior
interior_load_bearing              150 mm      shear walls
interior_partition                 100 mm      standard gypsum partition
interior_wet                       150 mm      bathroom/kitchen (waterproofing)
parapet                            200 mm      same as exterior
retaining                          250 mm      below-grade
fire_rated_2hr                     200 mm      stairwell enclosure
fire_rated_4hr                     250 mm      occupancy separation

Engineer may override; defaults apply when brief is silent.
```

#### 08.1.2 Centerline Convention

```
A wall is stored as a CENTERLINE (start + end + thickness).
Visible faces are computed:
   left_face = offset centerline by -thickness/2 (looking from start to end)
   right_face = offset by +thickness/2

Reasoning:
   - Single source of truth (centerline)
   - Thickness can change without re-drawing geometry
   - Engineer override of thickness flows automatically

When generating DXF:
   - Draw BOTH face lines on A-WALL (closed loop)
   - Do NOT draw centerline visible
   - Optionally include centerline on A-WALL-CENT (frozen by default)
```

#### 08.1.3 Wall Corner Joins (Level 2 — Simple)

```
At Level 2, corners use SIMPLE butt join:
   Two walls meeting at an angle → their face lines extend until they
   intersect; corner is closed at the intersection.
   
   NO boolean union.
   NO miter angle adjustment.
   
   Example — two perpendicular walls meeting:
   
       Wall A (horizontal)            Wall B (vertical)
       face_top      face_top
       ──────────    │
                     │
       ──────────    │
       face_bot      │
                     face_left      face_right
                     │              │
                     │              │
                     │              │
   
   After butt join at corner:
       ──────────┐
                 │
       ──────────│
                 │
                 │
                 │
   (The face_right of Wall B and face_top of Wall A clip each other)

The Level 3 wall boolean join (smooth corners, miter, etc.) is on roadmap.
```

#### 08.1.4 Wall Junction Tolerance

```
Two walls "meet" when their endpoint centerlines are within 1 mm (per §02.2).

If walls don't quite meet:
   - Snap to nearest endpoint within 50 mm during generation
   - If still mismatched → log warning; flag for engineer review

Wall T-junctions (one wall ends mid-another):
   - Endpoint of terminating wall must be ON the centerline of through wall
   - Tolerance: 1 mm perpendicular distance from centerline
```

#### 08.1.5 Exterior Wall Loop

```
Exterior walls form a CLOSED LOOP defining the building footprint.

Rule: every floor must have an exterior loop, even if floor is small
      (e.g., a roof terrace must have parapet walls).

Generation algorithm (simplified):
   1. Collect all rooms with at least one face on "outside"
   2. Trace outermost edges → produces exterior_loop
   3. Each segment becomes one Wall with type=exterior_load_bearing
   4. Default thickness 200 mm
```

#### 08.1.6 Interior Wall Generation

```
Interior walls separate two rooms.

Generation algorithm:
   1. For each pair of adjacent rooms (sharing an edge):
      - The shared edge becomes a Wall
      - Both rooms reference this wall in their wall_ids list
      - Wall type:
         - interior_wet if either room is is_wet_area
         - interior_load_bearing if structural requires (per civil analysis)
         - interior_partition otherwise (default)
      - Default thickness per §08.1.1
```

### 08.2 Room Polygon Construction

#### 08.2.1 From Brief to Polygon (Level 2)

```
Brief gives counts (3 bedrooms, 2 bathrooms, etc.), NOT dimensions.

Layout algorithm (simplified Level 2):
   1. Total area calculation:
      target_total_m2 = sum of (default_room_area per kind)
      Defaults:
         bedroom:      16 m² (master), 12 m² (others)
         bathroom:     4 m² (small), 6 m² (master en-suite)
         kitchen:      10 m²
         living:       24 m² (1-floor) or 30 m² (2+ floor)
         dining:       10 m²
         stair:        4 m²
         corridor:     3-5 m²

   2. Lot fitting:
      land_area = brief.land_area_sqw * 4 m²/sqw
      footprint_max = land_area * floor_area_ratio (typical 0.5-0.7)
      
   3. Floor selection:
      total_living_area / floors → footprint per floor
   
   4. Rectangle subdivision (simplest Level 2):
      Generate a rectangular outline matching footprint.
      Subdivide using axis-aligned cuts:
         - Public zone (living/dining/kitchen) on Ground
         - Private zone (bedrooms) on upper floors
         - Wet zones (bathroom/laundry) clustered for pipe runs
   
   5. Snap all vertices to §02.1 grid.

Level 3 will add layout aesthetics, circulation, view orientation.
Level 2 = "rooms are correct count, correct area, correctly snapped".
```

#### 08.2.2 Polygon Validation

```
Every Room.vertices must satisfy:

  ☐ Polygon is closed (last vertex implicitly connects to first)
  ☐ Polygon is simple (no self-intersection)
  ☐ Polygon is CCW (positive signed area per §07.5)
  ☐ Vertex count >= 3
  ☐ All vertices snap to grid (§02.1)
  ☐ Computed area matches stored area_sqm within 1%
  ☐ No two consecutive vertices are within 1 mm (no degenerate edges)
  ☐ First vertex is bottom-left (lowest Y, then lowest X tiebreaker)
```

#### 08.2.3 Room Adjacency Graph

```
After all rooms are placed:

   adjacency = { (room_a, room_b): shared_edge_length_mm }

A shared edge is a segment that lies on the boundary of both rooms.
Used for:
   - Wall placement (§08.1.6)
   - Circulation analysis
   - Pipe run optimization (S1)
   - Circuit zoning (E1)
```

### 08.3 Door & Window Placement

#### 08.3.1 Door Placement Rules

```
Rule 1 (location on wall):
   Door cannot start within 100 mm of either wall endpoint.
   Door cannot end within 100 mm of either wall endpoint.
   
   Why: column reinforcement + lintel bearing.

Rule 2 (room access):
   Every room (except void/corridor) must have at least 1 door.
   Bedroom doors face into corridor or living, not into another bedroom.
   Bathroom door is interior_wet wall; door has fire_rating None or "30 min".

Rule 3 (default door widths):
   Main entrance:               900 mm
   Bedroom door:                800 mm
   Bathroom door:               700 mm
   Storage / utility door:      700 mm
   Pocket door (small spaces):  700 mm
   Double main door:            1,600 mm (800 each leaf)
   Garage door (single):        2,400 mm
   Garage door (double):        4,800 mm

Rule 4 (door height):
   Default:                     2,100 mm
   Garage door:                 2,300 mm

Rule 5 (sill height):
   Default:                     0 mm (door starts at floor)
   Threshold for bathroom:      20 mm raised threshold acceptable

Rule 6 (swing direction):
   - Bedroom door: swings INTO bedroom (not into corridor)
   - Bathroom door: swings INTO bathroom (privacy)
   - Main entrance: swings INTO house (security + weather)
   - Closet: swings OUT of closet
   - Sliding door: when space < 1,500 mm clearance for swing
```

#### 08.3.2 Door Symbol on Plan (DXF Block)

```
Block name:                   DOOR_SINGLE_SWING
Insertion point:              hinge point
Default scale:                door width / 1000  (block defined at 1000mm)
Rotation:                     aligned with host_wall + swing direction

Components inside block:
   1. Door leaf rectangle (open position at 90°)
      width = block scaled width
      thickness = 35 mm (typical leaf)
   2. Swing arc
      radius = door width
      start angle 0°, end angle 90° (CCW for "in" swing)
   3. Hinge marker
      small circle, radius 25 mm, at insertion point
   4. XDATA tag with door.id

Other block variants:
   DOOR_DOUBLE_SWING
   DOOR_SLIDING
   DOOR_POCKET
   DOOR_FOLDING
   DOOR_GARAGE
```

#### 08.3.3 Window Placement Rules

```
Rule 1 (sill height):
   Living/dining/kitchen:       900 mm (default)
   Bedroom:                     900 mm
   Bathroom:                    1,500 mm (privacy)
   Stair landing:               1,100 mm (safety code)
   Floor-to-ceiling window:     0 mm (with safety glass or guard rail)

Rule 2 (head height):
   Default:                     2,100 mm (matches door head)
   Floor-to-ceiling:            2,400 mm

Rule 3 (default widths):
   Bedroom window:              1,200 mm (sliding) or 1,500 mm (casement)
   Bathroom window:              600 mm
   Living window (single):      1,500 mm
   Living window (large):       2,400 mm
   Kitchen window:              1,200 mm

Rule 4 (placement on wall):
   - Cannot start within 200 mm of either wall endpoint
   - Multiple windows on one wall must have ≥ 300 mm between them
   - Exterior windows should align vertically across floors (aesthetic)

Rule 5 (orientation):
   - Front facade: window placement should align with brief's facing direction
   - Bedrooms: prefer windows on cooler side (north/east for tropical Thailand)
   - West-facing windows: add note "consider sun shading"
```

#### 08.3.4 Window Symbol on Plan (DXF Block)

```
Block name:                   WINDOW_SLIDING_HORIZONTAL  (default)
                              WINDOW_CASEMENT
                              WINDOW_FIXED
                              WINDOW_AWNING

Insertion point:              left endpoint of window opening
Scale:                        width-only (height implied)

Components inside block:
   1. Two parallel lines on host wall (showing glazing position)
      offset = wall_thickness/4 from each face
   2. Frame indication (small ticks at left + right inside opening)
   3. XDATA tag with window.id
```

### 08.4 Floor & Stair Construction

#### 08.4.1 Floor Slab

```
Slab outline = exterior wall outer face on each floor.
   (Slab does NOT extend beyond exterior wall in MVP.)

Slab thickness:    150 mm default
                   200 mm for floors with heavy loads (parking above)

Slab edge treatment in Architecture plan:
   Show slab edge as continuous line on layer A-WALL
   (combines with exterior wall outer face)

Slab in Civil plan (C-SLAB):
   Outline + rebar layout placeholder + thickness callout
```

#### 08.4.2 Stair Generation

```
Algorithm (simplified Level 2):
   1. Determine flight count from F2F height:
      F2F = 3200 mm
      riser_height = 175 mm (default)
      tread_count = F2F / riser_height ≈ 18 risers, 17 treads (full straight)
   
   2. Total run length:
      length = (tread_count - 1) * tread_depth
              = 16 * 280 = 4,480 mm
   
   3. If straight stair too long:
      → switch to L-shaped (1 landing)
      → or U-shaped (2 landings)
   
   4. Stair envelope:
      width = 900 mm (default)
      length = computed
      width includes 100 mm wall on each side (if enclosed)

Stair drawing on plan:
   - Outline rectangle on layer A-STAR
   - Tread lines perpendicular to flight direction (n-1 lines)
   - Arrow indicating "UP" direction with "UP" text
   - Landing rectangle if L/U-shaped
   - Handrail line on layer A-STAR (offset 50 mm from wall side)
```

---

## 09. Discipline-Specific Conventions

### 09.1 Architecture

#### 09.1.1 Required Drawings (per DoD §3.1)

```
A1 — Floor Plans:        1 plan per floor
                         scale 1:50 (residential), 1:100 (larger)
                         each on its own paper sheet

A2 — Elevations:         4 facades (Front, Rear, Left, Right)
                         scale 1:50 or 1:100
                         shows windows + doors + roof line + ground line

A3 — Door Schedule:      XLSX with all door details
A4 — Window Schedule:    XLSX with all window details
A5 — Architecture BOQ:   XLSX with all architectural quantities
```

#### 09.1.2 Floor Plan Drawing Order

```
Draw in this order to ensure correct layering:

   1. Grid lines (A-GRID) — drawn first as reference
   2. Slab outline (A-WALL outer face) — defines footprint
   3. Walls (A-WALL) — all walls per §08.1
   4. Openings (A-DOOR, A-WINDOW) — cut into walls
   5. Door + window blocks (A-DOOR, A-WINDOW symbols)
   6. Stairs (A-STAR)
   7. Furniture (A-FURN) — schematic only, optional
   8. Room area boundary (A-ROOM-AREA) — closed polygon (hidden by default)
   9. Room labels (A-ROOM-NAME) — name + area
   10. Section markers (A-SECT-MARK)
   11. Dimensions (A-DIMS)
   12. Grid bubbles (A-GRID-IDEN)
   13. North arrow (A-NORTH)
   14. Drawing title text (A-ANNO-NOTE)

Title block + scale bar drawn in paper space (§11).
```

#### 09.1.3 Section Markers

```
Section line:           on layer A-SECT-MARK
                        thick line type DASHED2
                        spans the full plan width

Section bubble:         circle at each end of section line
                        contains letter (A, B, C, ...) inside
                        arrow on far side pointing in view direction
                        e.g., A——————————A    (view direction →)

Bubble diameter:        4 mm sheet (scaled by drawing scale)
Letter text height:     3.5 mm sheet
```

#### 09.1.4 Room Label Format

```
Each habitable room has a 2-line label centered in room:

   Bedroom 1            ← name (Sarabun EN; height per §05.2)
   16.0 m²              ← area (1 decimal place)

Optional 3rd line:
   FFL +0.00            ← only if floor level differs from default

Position:               geometric center of room polygon
                        OR adjusted to avoid overlap with furniture
```

#### 09.1.5 Elevation View Rules

```
Each elevation shows:
   - Building outline (vertical extent)
   - Ground line (horizontal, with hatch below indicating ground)
   - Floor lines (horizontal, FFL +0.00, +3.20, etc.)
   - Roof line (sloped per roof type)
   - All windows + doors on that facade
   - Wall finish indication (notes only at Level 2; hatch is Level 3)

NOT shown in Level 2:
   - Material textures
   - Shadow projection
   - Adjacent buildings (context)

Title format:           "FRONT ELEVATION" / "ELEVATION A" / "NORTH ELEVATION"
                        Choose ONE convention per project; document in title block.
```

### 09.2 Electrical

#### 09.2.1 Required Drawings (per DoD §3.2)

```
E1 — Single Line Diagram + Riser + Panel Schedule (PDF)
E2 — Load Schedule (XLSX)
E3 — Lighting RCP (Reflected Ceiling Plan) (PDF)
E4 — Receptacle Plan (PDF)
E5 — AutoLISP Script (text .lsp file)
```

#### 09.2.2 Symbol Sizes on Plan (at 1:50 scale)

```
Symbol                            Drawing size (model mm)
─────────────────────────────────────────────────────────
Downlight (recessed)              circle Ø150
Pendant light                      circle Ø200 + cross
Wall sconce                        triangle, 200 base
Surface fluorescent (1×40W)        rectangle 200 × 100
Surface fluorescent (2×40W)        rectangle 200 × 200
Light switch (1-gang)              square 100 × 100 with "S"
Light switch (2-gang)              square 100 × 100 with "S₂"
Dimmer switch                      square 100 × 100 with "DIM"
2-way switch                       square 100 × 100 with "S/2W"

Outlet (single, GP)                square 100 × 100 with "GP"
Outlet (double, GP)                rectangle 200 × 100 with "GP×2"
Outlet (GFCI)                      square 100 × 100 with "GFCI"
Outlet (dedicated, e.g., AC)       square 100 × 100 with "AC"
Outlet (floor box)                 square 200 × 200 with "FB"
EV charging outlet                 square 200 × 200 with "EV"

Panel (distribution)               rectangle 600 × 200 with "LP1"
Sub-panel                          rectangle 400 × 200 with "SP1"
Main breaker (MDB)                 rectangle 800 × 300 with "MDB"
Smoke detector                     circle Ø200 with "SD"
Fire alarm                         circle Ø200 with "FA"
Doorbell                           circle Ø100 with "DB"

Symbol color:                      uses layer color (per §03.3)
Symbol rotation:                   aligned with wall direction (for wall-mounted)
                                   0° (horizontal) for ceiling-mounted
```

#### 09.2.3 Circuit Notation

```
Each circuit labeled at the panel:
   LP1-1   Lighting Living Room
   LP1-2   Lighting Bedroom 1, 2, 3
   LP1-3   Outlets Living Room
   ...
   
Circuit line on plan:
   Layer:      E-LITE-CIRC or E-POWR-CIRC
   Linetype:   CONTINUOUS
   Width:      thin (color 2 or 5 plot weight)
   
   Endpoint labels at branch points:
      "LP1-1" near panel
      Slash mark across line indicates wire count change:
         / (1 line)   = 2 wires (live + neutral)
         // (2 lines) = 3 wires (live + neutral + ground)
         /// (3 lines)= 4 wires (3 phases + neutral)

Cable size annotation:
   Format:     2C × 2.5 mm² (PVC)
   Position:   alongside circuit line at branch point
   Text height: 2.5 mm sheet
```

#### 09.2.4 Panel Schedule Format

```
Each panel schedule has columns:
   Circuit #
   Description (e.g., "Lighting Bedroom 1")
   Connected Load (W)
   Voltage (V)
   Phase (L1 / L2 / L3 — for 3-phase only)
   Wire size (mm²)
   Breaker (A)
   Demand factor (per usage class)
   Demand load (W)
   Remarks

Standard residential panel:
   Single-phase 220V (Thailand grid)
   Main breaker: typically 63A or 100A
   Branch circuits: typically 16A, 20A, or 32A
```

#### 09.2.5 Grounding Convention

```
Default ground system:    TN-C-S (Thai residential standard)
Earth electrode:          shown in SLD as triangle with ground hatch
Bonding:                  shown for water/gas pipes, structural steel
   
TN-C-S note in panel:     "Earth electrode resistance ≤ 5Ω"
```

### 09.3 Civil / Structural

#### 09.3.1 Required Drawings (per DoD §3.3)

```
C1 — Structural Calculation (PDF)
C2 — Rebar Schedule (XLSX)
C3 — Load Combinations (PDF)

Implicit drawings (referenced from C1):
   - Foundation Plan (typically integrated into C1 as figure)
   - Column Layout (integrated)
   - Beam Layout (integrated)
   - Slab Reinforcement (Level 3)
```

#### 09.3.2 Material Standards

```
Concrete grades (Fc'):
   Fc' = 240 ksc       (residential standard, ~24 MPa)
   Fc' = 280 ksc       (residential medium-load, ~28 MPa)
   Fc' = 320 ksc       (high-load areas, ~32 MPa)
   
   ksc = kgf/cm² (Thai convention)
   1 MPa = 10.197 ksc

Rebar grades (Fy):
   SD30 (round bar)     Fy = 3,000 ksc (~300 MPa) — RB6, RB9
   SD40 (deformed)      Fy = 4,000 ksc (~400 MPa) — DB10, DB12, ...
   SD50 (deformed)      Fy = 5,000 ksc (~500 MPa) — DB16, DB20, DB25
   
Rebar size convention:
   RB6       round bar 6 mm diameter
   DB10      deformed bar 10 mm
   DB12      deformed bar 12 mm
   DB16      deformed bar 16 mm
   DB20      deformed bar 20 mm
   DB25      deformed bar 25 mm
   DB32      deformed bar 32 mm
```

#### 09.3.3 Member Tagging

```
Columns:                  C1, C2, C3, ... (numbered grid-wise)
Beams:                    B1, B2, B3, ... (numbered floor-wise)
Foundations:              F1, F2, F3, ... (per column)
Slabs:                    S1, S2, S3, ... (per floor)
Walls (load-bearing):     LW1, LW2, ...
Lintels:                  L1, L2, ... (above doors/windows)
Stair flights:            SF1, SF2, ...

Tag placement on plan:
   Layer:        C-TEXT
   Position:     center of member (column) or center of span (beam)
   Text height:  3.5 mm sheet
   Format:       just the tag (e.g., "C1") or with size (e.g., "C1\n300×300")
```

#### 09.3.4 Load Notation

```
Dead load (DL):        weight of structure + finishes
                       residential typical 4-6 kN/m²

Live load (LL):        per use:
                       residential bedroom:  2.0 kN/m²
                       residential corridor: 3.0 kN/m²
                       residential stair:    3.0 kN/m²
                       residential balcony:  4.0 kN/m²

Wind load (W):         per ASCE 7 / TIS 1311
                       Thailand basic wind speed ~24-26 m/s

Seismic load (E):      per TIS 1301 (Thai seismic code)
                       Bangkok zone: low-to-moderate seismic
                       
Snow load:             N/A in Thailand
```

#### 09.3.5 Load Combinations (C3)

```
Per ACI 318 / TIS 1301 (LRFD):

   U1:   1.4 DL
   U2:   1.2 DL + 1.6 LL
   U3:   1.2 DL + 1.0 LL + 1.0 W       (or ± W in each direction)
   U4:   1.2 DL + 1.0 LL + 1.0 E       (seismic, Thai code)
   U5:   0.9 DL + 1.0 W
   U6:   0.9 DL + 1.0 E
   
Critical combination is the highest of U1-U6 per member.
Worst-case combination is shown in member design summary in C1.
```

### 09.4 Sanitary / Plumbing

#### 09.4.1 Required Drawings (per DoD §3.4)

```
S1 — Pipe Layout (PDF)
S2 — Fixture Schedule (XLSX)
S3 — Pump & Tank Calculation (PDF)

Implicit drawings (in S1):
   - Cold + hot water supply plan
   - Drainage + vent plan
   - Riser diagram (optional in MVP)
```

#### 09.4.2 Pipe Diameter Standard

```
Pipe sizes (mm equivalent, but display in inches per Thai convention):

Cold water supply:
   1/2"  (15 mm)   small branch to fixture
   3/4"  (20 mm)   branch line
   1"    (25 mm)   main from tank
   1.5"  (40 mm)   trunk line

Hot water supply:
   1/2"  (15 mm)   branch
   3/4"  (20 mm)   main

Drainage:
   2"    (50 mm)   lavatory drain
   3"    (75 mm)   shower/sink drain, vent
   4"    (100 mm)  toilet drain, main soil stack

Vent:
   2"    (50 mm)   branch vent
   3"    (75 mm)   main vent stack to roof

Display format on plan:
   Cold:    "1/2\"" or "Ø15"
   Hot:     "1/2\" HW" or "Ø15 HW"
   Drain:   "Ø50" or "2\"D" or "2\" SOIL"
```

#### 09.4.3 Pipe Materials

```
Material            Used for
─────────────────────────────────────────────────
PVC (white)         Cold water (low pressure)
                    Sewer + drainage
                    Vent stacks
PP-R (green)        Hot + cold water (residential typical)
PE-X                Hot + cold water (alternative)
HDPE                Sub-soil drainage + stormwater
Copper              Hot water (high-end residential)
Stainless steel     Special applications only

Default for residential MVP:
   Cold water:      PP-R (PN16 rating)
   Hot water:       PP-R (PN20 rating)
   Drainage:        PVC (sewer grade)
   Vent:            PVC
```

#### 09.4.4 Fixture Units (WSFU / DFU)

```
Per IPC / วสท. standard:

Fixture                  WSFU (cold)  WSFU (hot)  DFU
─────────────────────────────────────────────────────
Lavatory                 1.0          0.5         1
Bathtub                  4.0          1.5         2
Shower                   4.0          1.5         2
Water closet (flush)     5.0          0.0         4
Bidet                    1.0          0.5         2
Sink (kitchen)           1.4          1.4         2
Dishwasher               1.4          1.4         2
Washing machine          4.0          1.0         3
Floor drain              0.0          0.0         2
Hose bibb                2.5          0.0         0

Used in S2 (Fixture Schedule) and S3 (calc) to size pipes + tanks.
```

#### 09.4.5 Drainage Slope Convention

```
Minimum slope (per pipe diameter):
   2"  (50 mm):       1:50  (2%)   minimum
   3"  (75 mm):       1:100 (1%)   minimum
   4"  (100 mm):      1:100 (1%)   minimum
   6"  (150 mm):      1:200 (0.5%) minimum
   8"+ (200 mm+):     1:200 (0.5%) minimum

Marked on plan with arrow + ratio:
   Format:      → SLOPE 1:100
   Direction:   arrow points down-slope (downstream)
   Layer:       S-TEXT
```

---

## 10. Title Block, North Arrow, Scale Bar

### 10.1 Title Block Layout (A3 Default)

```
Region: bottom-right corner of sheet
Dimensions: 180 mm × 80 mm (paper space)

Content layout:
   ┌────────────────────────────────────────────────────────────┐
   │ [LOGO]   PROJECT NAME                          SHEET NUMBER │
   │          {project.name}                             {sheet} │
   │                                                            │
   │ PROJECT ADDRESS                            DRAWING TITLE   │
   │ {project.address_or_lot_info}             {title}          │
   │                                                            │
   │ DRAWN BY     CHECKED BY     APPROVED BY    DATE   SCALE    │
   │ {drawer}     {checker}      {engineer}     {date} {scale}  │
   │                                                            │
   │ REV   DATE         DESCRIPTION             AUDIT TAG       │
   │  -    {today}      Initial issue           {scaffold_tag}  │
   └────────────────────────────────────────────────────────────┘
```

### 10.2 Required Title Block Fields

```
Required (every sheet):
   ☐ Project name
   ☐ Sheet number (e.g., A-01, E-02)
   ☐ Drawing title (e.g., "GROUND FLOOR PLAN")
   ☐ Scale (e.g., "1:50")
   ☐ Date
   ☐ SCAFFOLD logo (PNG/SVG embedded)
   ☐ Audit tag SCAFFOLD-RUN:...
   ☐ Sheet size (A3 / A1 / etc.) — small text bottom

Optional but recommended:
   ☐ Drawer / Checker / Approved-by names
   ☐ Engineer signoff (placeholder until §6 GA criteria met)
   ☐ Engineer license number (placeholder)
   ☐ Revision number + history
   ☐ Project address
   ☐ Client name
```

### 10.3 Sheet Numbering Convention

```
Format:   {Discipline}-{Sequence}
Examples:
   A-01    Architecture sheet 1 (Floor Plans Ground)
   A-02    Architecture sheet 2 (Floor Plans 2nd)
   A-03    Architecture sheet 3 (Elevations)
   A-04    Architecture sheet 4 (Sections)
   E-01    Electrical sheet 1 (SLD + Panel Schedule)
   E-02    Electrical sheet 2 (Lighting Plan)
   E-03    Electrical sheet 3 (Receptacle Plan)
   S-01    Sanitary sheet 1 (Pipe Layout)
   S-02    Sanitary sheet 2 (Riser + Calc)
   C-01    Civil sheet 1 (Foundation + Column Layout)
   C-02    Civil sheet 2 (Beam Layout)
   C-03    Civil sheet 3 (Detail + Calc)
   X-01    Project Summary
```

### 10.4 North Arrow Specification

```
Position:                top-right corner of plan area (just inside drawing area)
                         OR top-left if top-right has other content
Size:                    50 mm diameter circle (paper space)
                         scaled to model space at drawing scale
Style:
   ┌─ Circle outline (layer X-NORT)
   ├─ "N" letter at top
   ├─ Arrow pointing to NORTH (per actual orientation)
   └─ Arrow style: solid triangle filled

Rotation:                
   If building is axis-aligned and faces north → arrow points UP (90°)
   If building faces east → arrow points LEFT (180°)
   If building faces south → arrow points DOWN (270° / -90°)
   If building faces west → arrow points RIGHT (0°)

Letter "N" always upright (no rotation).
```

### 10.5 Scale Bar

```
Position:                below or beside title block
Size:                    100 mm long (at drawing scale)
                         e.g., at 1:50 scale, scale bar represents 5 m
Divisions:               5 segments alternating black/white
Labels:                  "0  1  2  3  4  5 m" below the bar

Layer:                   X-SCAL-BAR
```

---

## 11. Drawing Layout (Paper Space)

### 11.1 Sheet Composition

```
A3 sheet (default for residential):
   Sheet size:       420 × 297 mm
   Margin:           10 mm all sides
   Drawing area:     400 × 277 mm available
   Title block:      180 × 80 mm (bottom-right)
   
   Available for drawing content: ~390 × 195 mm

A1 sheet (large plans):
   Sheet size:       841 × 594 mm
   Title block:      same proportions (scaled up)
```

### 11.2 Viewport Configuration

```
Each paper space layout contains 1 or more viewports.

Default: 1 viewport showing the drawing at the sheet's scale.

Viewport properties:
   Layer:           X-VIEW-PORT
   Visible:         frame is plotted as continuous line, color 7
   Locked:          YES (prevent accidental zoom changes)
   Clipping:        rectangular (or polygonal for detail callouts)

For multiple viewports (e.g., 4 elevations on one sheet):
   Arrange in 2×2 grid
   Each viewport = one elevation
   Labels below each viewport: "FRONT", "RIGHT", "REAR", "LEFT"
```

### 11.3 Scale Selection by Drawing Type

```
Floor plans (residential):     1:50 (default)  | 1:100 (small house) | 1:75 (Thai standard)
Elevations:                    1:50 | 1:100
Sections:                      1:50 | 1:100
Details (Level 3 only):        1:10 | 1:20
Site plan:                     1:200 | 1:500
Reflected ceiling plan:        1:50 (matches floor plan)
Plumbing layout:                same as floor plan it overlays
Electrical layout:              same as floor plan it overlays
```

### 11.4 Multi-Sheet Coordination

```
When drawings span multiple sheets:
   - Match line shown on plan (perpendicular to drawing direction)
   - "MATCH LINE — SEE SHEET A-02" text label
   - Layer X-MATCH (color 1, linetype PHANTOM)
   - Reference grid identifiers consistent across sheets

Sheet index (X-01 Project Summary):
   Lists every sheet number + title + revision
   Last page of project summary
```

---

## 12. Symbol Library Reference

### 12.1 Block Naming Convention

```
Format:    {DISCIPLINE}_{ELEMENT}_{VARIANT}

Architecture:
   ARCH_DOOR_SINGLE         single-swing door
   ARCH_DOOR_DOUBLE         double-swing door
   ARCH_DOOR_SLIDING        sliding door
   ARCH_DOOR_POCKET         pocket door
   ARCH_DOOR_GARAGE         garage door
   ARCH_WINDOW_SLIDING_H    horizontal sliding window
   ARCH_WINDOW_CASEMENT     casement window
   ARCH_WINDOW_FIXED        fixed window
   ARCH_NORTH_ARROW         north arrow symbol
   ARCH_SCALE_BAR           scale bar (100mm reference)
   ARCH_GRID_BUBBLE         column grid bubble
   ARCH_SECTION_MARK        section line marker
   ARCH_LEVEL_MARK          floor level marker (▽ +0.00)

Electrical:
   ELEC_LITE_DOWNLITE       recessed downlight
   ELEC_LITE_PENDANT        pendant light
   ELEC_LITE_FLUOR_1X       fluorescent 1×40W
   ELEC_LITE_FLUOR_2X       fluorescent 2×40W
   ELEC_SWITCH_1G           1-gang switch
   ELEC_SWITCH_2G           2-gang switch
   ELEC_SWITCH_3G           3-gang switch
   ELEC_SWITCH_DIM          dimmer
   ELEC_SWITCH_2WAY         2-way switch
   ELEC_OUTLET_GP           general-purpose outlet
   ELEC_OUTLET_GFCI         GFCI outlet (bathroom/kitchen)
   ELEC_OUTLET_AC           dedicated AC outlet
   ELEC_OUTLET_EV           EV charging outlet
   ELEC_PANEL_MAIN          main distribution panel
   ELEC_PANEL_SUB           sub-panel
   ELEC_SMOKE_DETECTOR      smoke detector
   ELEC_FIRE_ALARM          fire alarm

Civil:
   CIVL_COLUMN_SQ           square column (sized at insert)
   CIVL_COLUMN_RECT         rectangular column
   CIVL_COLUMN_ROUND        round column
   CIVL_FOOTING_SQ          square footing
   CIVL_REBAR_TIE           tie/stirrup detail

Sanitary:
   SANI_WC_FLUSH            standard water closet
   SANI_LAVATORY            lavatory basin
   SANI_BATHTUB             bathtub
   SANI_SHOWER_HEAD         shower head
   SANI_KITCHEN_SINK_S      kitchen sink single bowl
   SANI_KITCHEN_SINK_D      kitchen sink double bowl
   SANI_FLOOR_DRAIN         floor drain
   SANI_PUMP_PRESSURE       pressure pump
   SANI_TANK_OVERHEAD       overhead water tank
   SANI_TANK_UNDERGROUND    underground tank
```

### 12.2 Block Standards

```
Insertion point:           usually centroid or hinge point (described per block)
Default scale:             1.0 (1:1 — block defined at actual size)
Default rotation:          0° (point right; rotate per host wall)
XDATA:                     SCAFFOLD appid + object UUID (for round-trip)

Block library storage:     src/backend/app/exports/dxf/blocks/*.dwg
                           or generated at runtime via ezdxf if simple

Custom blocks (Level 3):   not allowed in MVP; use standard library only.
```

### 12.3 Symbol Visual Reference

```
This section's intent: every implementor sees the same symbol meaning.

Door (single swing):
                ─────────┐
                          \
                           \
                            \    ← swing arc
                            ┃    ← door leaf
                            ┃
                ┃───────────┃    ← wall with opening
                            
Window (sliding):
                            
   ───────── ─────────────  ── outer wall face
            │ ╱ ╱ ╱ ╱ ╱ │      ← glazing indication
            │ ╲ ╲ ╲ ╲ ╲ │      ← (parallel lines)
   ───────── ─────────────  ── inner wall face

Light (downlight):
                ●               ← circle filled OR
                ○               ← circle outline (per layer color)

Outlet (general purpose):
                ┌─┐
                │GP│            ← labeled square
                └─┘

Column (square):
                ┌──┐
                │  │            ← square outline
                └──┘            ← may be hatched at Level 3

Water closet (plan view):
                ┌──┐
                │○ │            ← bowl outline + tank
                └──┘
                
Lavatory (plan view):
                  ╭───╮
                 │ ○  │         ← basin outline + drain
                  ╰───╯
```

---

## 13. Cross-References (Standards)

### 13.1 Why Cross-Reference

```
Where this document says "default thickness 200 mm for exterior wall":
   → who decided 200? → AIA / Thai construction norms

When in doubt, agents must NOT invent. They must:
   1. Look up the cross-reference here
   2. If no cross-reference → ask Engineer-of-Record
```

### 13.2 Standards Referenced

```
Standard            Issued by                        Applies to
─────────────────────────────────────────────────────────────────
AIA CAD Layer       American Institute of Architects Layer naming (§03)
   Guidelines 2nd Ed
ISO 13567           ISO                              Layer organization
                                                     (international parallel)
NCS                 National CAD Standard (US)       Drawing conventions
                                                     (US parallel reference)
TIS 1301:2552       Thai Industrial Standards        Seismic loading (Thailand)
TIS 1311            Thai Industrial Standards        Wind loading (Thailand)
TIS 1500            Thai Industrial Standards        Steel deformed bar
   (rebar specs)
วสท. 1015-2547       สมาคมวิศวกรรมสถานฯ              Reinforced concrete design
วสท. 1018-2557       สมาคมวิศวกรรมสถานฯ              Residential design
วสท. 2001-2545       สมาคมวิศวกรรมสถานฯ              Plumbing & sanitary
วสท. 022001-22       สมาคมวิศวกรรมสถานฯ              Electrical wiring
ACI 318              American Concrete Institute     Concrete reinforcement
                                                     (international reference)
IEC 60364            IEC                              Electrical installations
IPC 2018             International Plumbing Code     Plumbing reference
PD-CAD-A             Royal Decree, Thailand          Building Control Act
                                                     (setbacks, height limits)
```

### 13.3 When Standards Conflict

```
Priority order (highest first):
   1. Royal Decree / Thai law       (binding by law)
   2. TIS (Thai Industrial Standards)
   3. วสท. (Thai engineering association)
   4. International standards (ACI, IEC, IPC, NCS, AIA, ISO)
   5. SCAFFOLD internal convention (this document)

If Thai standard contradicts international → Thai wins.
Document the conflict + decision in §15 Glossary if it recurs.
```

### 13.4 Examples of Where Standards Apply

```
"Wall thickness 200 mm" cites:
   → Thai construction norms (typical residential)
   → Not a hard standard; engineer override allowed

"Concrete grade 240 ksc" cites:
   → TIS 20 (Portland cement)
   → วสท. 1015 (RC design)
   → Engineer signoff required to use lower grade

"Setback front 4 m" cites:
   → Royal Decree on Buildings B.E. 2522 (zone-dependent)
   → Engineer must verify per actual zoning

"Cable 2.5 mm² for 16A circuit" cites:
   → IEC 60364-5-52 (cable sizing)
   → วสท. 022001-22 (Thai wiring)

"Drainage slope 1:100 for Ø100 pipe" cites:
   → IPC + วสท. 2001
   → Hard minimum; cannot go shallower
```

---

## 14. Acceptance Criteria for Generated Drawings

Per drawing type, the criteria a generated artifact MUST meet to be considered compliant with this convention document.

### 14.1 DXF Floor Plan (A1)

```
☐ Layers present (all from §03.2):
  A-WALL, A-DOOR, A-WINDOW, A-OPENING, A-ROOM-NAME,
  A-DIMS, A-GRID, A-NORTH, A-TITLE, A-ANNO-NOTE

☐ Layer colors match §03.2

☐ $INSUNITS = 4 (mm)

☐ All walls drawn as TWO face lines per §08.1.2 (centerline implicit)

☐ All exterior walls form a closed loop

☐ All doors have:
   - Block insertion on A-DOOR
   - XDATA carrying door.id
   - Swing direction visible

☐ All windows have:
   - Block insertion on A-WINDOW
   - XDATA carrying window.id
   - Glazing lines visible

☐ All rooms have:
   - Closed polygon on A-ROOM-AREA
   - Label (name + area) on A-ROOM-NAME
   - Centered in polygon

☐ Dimensions present per §06.3 required minimums

☐ Grid lines present if any column grid exists

☐ North arrow on A-NORTH per §10.4

☐ Title block on A-TITLE per §10.1 (in paper space)

☐ Audit tag SCAFFOLD-RUN:proj:v:run:exp embedded as XDATA on title block

☐ All vertices snap to grid (§02.1)

☐ DXF version AC1024 (R2010) or later

☐ Opens in AutoCAD LT 2020+ without errors
```

### 14.2 PDF Drawing Sheet

```
☐ Page size matches sheet (A3 default)

☐ Margin 10 mm preserved

☐ Title block bottom-right, fully populated

☐ Embedded fonts (Sarabun for Thai)

☐ Vector-based content (no raster except logo)

☐ Audit tag in XMP metadata (per Test Handoff File 02 §2)

☐ No mojibake (per Test Handoff File 04)

☐ Plot weights per §04.2 (proper line thickness)

☐ Scale bar visible per §10.5

☐ Drawing scale matches title block declared scale
```

### 14.3 XLSX Schedule (A3, A4, A5, E2, S2, C2)

```
☐ Header row with required columns per §09 discipline section

☐ Hidden metadata sheet with audit tag

☐ Column widths sized for content

☐ Numbers formatted per §01.1 unit conventions

☐ Currency cells in THB with comma separator

☐ Formula cells calculate correctly

☐ No mojibake in any cell

☐ Audit tag in metadata sheet

☐ At least 1 column for ID / tag (Door ID, Window ID, etc.)
```

### 14.4 Discipline-Specific Acceptance (per §09)

#### 14.4.1 Architecture

```
☐ A1 Floor Plan per §14.1 + drawing order per §09.1.2
☐ A2 Elevation per §09.1.5
☐ A5 BOQ per §14.3 + columns per §09.1 + price source attribution
```

#### 14.4.2 Electrical

```
☐ E1 SLD shows main breaker spec + grounding
☐ E2 Load Schedule has WSFU-equivalent loads + wire sizes per §09.2.4
☐ E3 RCP shows light fixtures + switches per room
☐ E4 Receptacle plan shows outlets + GFCI in wet areas
☐ Circuit notation per §09.2.3
```

#### 14.4.3 Civil

```
☐ C1 lists Fc' + Fy + load types per §09.3.4
☐ C2 lists members by tag + rebar sizes per §09.3.2
☐ C3 lists all 6 ACI/TIS load combinations per §09.3.5
☐ Seismic zone referenced per §09.3.4
```

#### 14.4.4 Sanitary

```
☐ S1 shows both supply + drainage on separate layers per §03.5
☐ Pipe diameters labeled per §09.4.2 convention
☐ Drainage slopes shown per §09.4.5
☐ S2 lists fixtures with WSFU + DFU per §09.4.4
☐ S3 shows tank size in liters / m³ + pump head + flow rate
```

### 14.5 Test Mapping

```
Each criterion in §14 maps to a test in the Test Handoff (File 02):

§14.1 DXF layers          → File 02 §8.1 TestDXFLayers
§14.1 DXF geometry        → File 02 §8.1 TestDXFGeometry
§14.1 DXF XDATA           → File 02 §8.1 TestDXFXDATA
§14.2 PDF compliance      → File 02 §2-6 PDF semantic tests
§14.3 XLSX compliance     → File 02 §7 XLSX semantic tests
§14.4 Architecture        → File 02 §2 TestA1FloorPlans
§14.4 Electrical          → File 02 §3 TestE1SingleLineDiagram
§14.4 Civil               → File 02 §5 TestC1StructuralCalculation
§14.4 Sanitary            → File 02 §4 TestS1PipeLayout

If you add a new convention here → add a test in Test Handoff.
If you add a new test there → check it asserts a convention from here.
```

---

## 15. Glossary

| Term | Meaning |
|---|---|
| **WCS** | World Coordinate System — the master coordinate frame (§01.2) |
| **FFL** | Finished Floor Level — top of slab elevation (§01.3) |
| **F2F** | Floor-to-Floor height (typically 3,200 mm) |
| **Centerline** | The line along the middle of a wall (§08.1.2) |
| **Snap grid** | Quantized coordinate increments (§02.1) |
| **Butt join** | Simple wall corner without smoothing (§08.1.3) — Level 2 |
| **ACI** | AutoCAD Color Index — color number 1-255 (§04.1) |
| **WSFU** | Water Supply Fixture Unit — sanitary load measure (§09.4.4) |
| **DFU** | Drainage Fixture Unit (§09.4.4) |
| **CCW** | Counter-clockwise — positive polygon orientation (§07.5) |
| **Layer 0** | AutoCAD default layer; never use for geometry (§03.1) |
| **Block** | Reusable named symbol (§12) |
| **XDATA** | Extended Entity Data — carries metadata in DXF (§07.8) |
| **CTB** | Color-Dependent Plot Style — maps color → line weight (§04.2) |
| **GFCI** | Ground Fault Circuit Interrupter — bathroom/kitchen outlet (§09.2.2) |
| **MDB** | Main Distribution Board (§09.2.2) |
| **DB** | Deformed Bar (rebar) — e.g., DB10 = 10 mm (§09.3.2) |
| **RB** | Round Bar — e.g., RB6 = 6 mm (§09.3.2) |
| **PN16** | Pipe Pressure Nominal 16 bar (§09.4.3) |
| **PP-R** | Polypropylene Random — pipe material (§09.4.3) |
| **TN-C-S** | Earthing system (Thai residential standard) (§09.2.5) |
| **Fc'** | Compressive strength of concrete (ksc) |
| **Fy** | Yield strength of steel (ksc) |
| **ksc** | kgf/cm² — Thai stress unit (≈ 0.098 MPa) |
| **กว.** | Thai engineer license (วุฒิวิศวกร) |
| **วสท.** | สมาคมวิศวกรรมสถานแห่งประเทศไทย |
| **AIA** | American Institute of Architects |
| **TIS** | Thai Industrial Standards Institute |
| **NCS** | National CAD Standard (US) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial from-scratch lock for 4 disciplines |

---

## Acknowledgments

```
This document exists because นายท่าน asked the question that no one had asked:
"แล้วถ้า อ้างอิงตามแปลนบ้าน รูป AutoCAD ... ภาพวางยังไง ตั้ง Node แบบไหน 
 หรือ สร้าง Wall Floor ยังไง?"

Without this document, every implementor would invent their own convention.
With it, there is a single source of truth.

The hardest part of this work was deciding NOT to copy Mozart's Electrical
convention as the foundation. Mozart was Electrical-heavy; SCAFFOLD must be
4-discipline balanced from day one. From-scratch was the right call.

Future revisions will add Level 3 features as the product matures.
This v1.0 is the Level 2 contract.

When in doubt: look up the section, then ask Engineer-of-Record.
When still in doubt: do NOT invent. ASK.
```

---

## End of BIM Geometry and Drawing Convention

```
This is the BIM contract. Every generator MUST honor every section.
Every test MUST assert criteria from §14.
Every engineer reviewing output MUST cite section numbers in feedback.

If this document conflicts with code → fix the code.
If this document conflicts with the test handoff → cross-reference §14.5.
If this document conflicts with the DoD → DoD wins for scope; this doc wins
  for HOW to draw.

The lock is the freedom. The convention enables completion.
```

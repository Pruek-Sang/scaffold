# SCAFFOLD BIM Geometry Convention — Addendum v1.1

**Document:** `SCAFFOLD_BIM_GEOMETRY_CONVENTION_ADDENDUM_v1.1.md`
**Created:** 2026-05-20
**Status:** LOCKED — adds conventions for 4 new documents
**Supersedes:** Nothing; this is purely additive to v1.0
**Audience:** Generator implementer for A6, A7, C4, X3

---

## How to Use This Addendum

```
This file extends SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md v1.0
to cover 4 new document types added in DoD v1.1.

Sections to add:
- §03 Layer Convention: new layers per new document type
- §09 Discipline-Specific: new sub-sections per document
- §14 Acceptance Criteria: new entries

Original v1.0 sections stay unchanged.
```

---

## §03 Addendum — New Layers

### §03.8 Site-Level Layers (for X3 Site Plan)

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `X-LOT-BNDR` | Lot boundary line | 7 | CONTINUOUS (thick) |
| `X-LOT-DIMS` | Lot dimension lines | 3 | CONTINUOUS |
| `X-LOT-LABL` | Lot ID, area, address text | 7 | n/a |
| `X-SETB-LINE` | Setback lines (front, rear, sides) | 1 | DASHED |
| `X-SETB-DIMS` | Setback dimension values | 1 | n/a |
| `X-DRVE-WAY` | Driveway outline + hatch | 8 | CONTINUOUS |
| `X-ADJC-PROP` | Adjacent property indication | 9 | DASHED |
| `X-UTIL-ELEC` | Electric utility connection symbol | 5 | CONTINUOUS |
| `X-UTIL-WATR` | Water utility connection symbol | 5 | CONTINUOUS |
| `X-UTIL-SEWR` | Sewer/drainage utility symbol | 6 | CONTINUOUS |
| `X-COMP-NOTE` | Compliance notes + table | 7 | n/a |
| `X-NORT` | North arrow (large for site) | 7 | CONTINUOUS |

### §03.9 Section Cut Layers (for A6 Building Sections)

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `A-SECT-CUT` | Walls cut by section plane (thick outline) | 7 | CONTINUOUS |
| `A-SECT-CUT-HATCH` | Hatch pattern in cut surfaces | 7 | n/a (hatch) |
| `A-SECT-VISIBLE` | Geometry visible beyond cut (thin) | 8 | CONTINUOUS |
| `A-SECT-HIDDEN` | Hidden/obscured edges | 8 | DASHED |
| `A-SECT-FLOR-LEVL` | Floor level markers (FFL) | 7 | n/a |
| `A-SECT-CEIL-HGHT` | Ceiling height arrows | 3 | CONTINUOUS |
| `A-SECT-WALL-THCK` | Wall thickness annotations | 3 | CONTINUOUS |
| `A-SECT-GRND-LINE` | Ground line | 7 | CONTINUOUS (thick) |
| `A-SECT-FNDN` | Foundation cross-section below ground | 7 | CONTINUOUS |
| `A-SECT-ROOF` | Roof structure (rafter/truss schematic) | 7 | CONTINUOUS |
| `A-SECT-DIMS` | Section-specific dimensions | 3 | CONTINUOUS |
| `A-SECT-TAGS` | Section marker tags (A-A, B-B labels) | 7 | n/a |

### §03.10 Roof Plan Layers (for A7)

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `A-ROOF-OUTL` | Roof outline (matches building + eaves) | 7 | CONTINUOUS (thick) |
| `A-ROOF-RIDG` | Ridge lines | 7 | CONTINUOUS (thick) |
| `A-ROOF-HIP` | Hip lines | 7 | CONTINUOUS (medium) |
| `A-ROOF-VALL` | Valley lines | 7 | CONTINUOUS (medium) |
| `A-ROOF-EAVE` | Eave lines | 7 | CONTINUOUS |
| `A-ROOF-SLOPE` | Slope direction arrows + ratio | 3 | CONTINUOUS |
| `A-ROOF-DRAIN` | Downspout + drainage flow | 5 | CONTINUOUS |
| `A-ROOF-SKYL` | Skylight outlines | 4 | CONTINUOUS |
| `A-ROOF-SOLR` | Solar panel zones (if applicable) | 2 | CONTINUOUS |
| `A-ROOF-NOTE` | Roof material notes | 7 | n/a |

### §03.11 Foundation Plan Layers (for C4)

| Layer | Purpose | Default Color | Linetype |
|---|---|---|---|
| `C-FOUN-FTNG` | Footing outlines (filled square/rectangle) | 7 | CONTINUOUS |
| `C-FOUN-PILE` | Pile locations (if pile foundation) | 7 | CONTINUOUS |
| `C-FOUN-GRBM` | Grade beam connections | 7 | DASHED |
| `C-FOUN-TAGS` | Footing tags (F1, F2, ...) | 7 | n/a |
| `C-FOUN-DIMS` | Footing dimensions | 3 | CONTINUOUS |
| `C-FOUN-COLM-REF` | Column position reference (×, +) | 6 | n/a |
| `C-FOUN-SCHE` | Footing schedule table | 7 | n/a |
| `C-FOUN-NOTE` | Soil notes + engineer caveats | 7 | n/a |
| `C-FOUN-GRID` | Structural grid | 4 | CENTER |

---

## §09 Addendum — Discipline-Specific Conventions

### §09.5 X3 Site Plan Conventions

#### §09.5.1 Required Elements

```
Every Site Plan MUST include:
1. Lot boundary as closed polygon (X-LOT-BNDR)
2. Building footprint matching A1 (X-LOT-BNDR with different style)
3. All 4 setback lines (X-SETB-LINE)
4. Setback dimensions (X-SETB-DIMS)
5. Driveway from public road (X-DRVE-WAY)
6. North arrow (large, ~50mm sheet)
7. Adjacent property indication (4 sides)
8. Utility connection symbols (water, electric, sewer)
9. Compliance check table (X-COMP-NOTE)
```

#### §09.5.2 Setback Standards (Thai Building Control Act)

```
Residential low-rise (default values):
  Front setback (from public road):     4.0 m minimum
  Rear setback:                         2.0 m minimum
  Side setbacks (each):                 2.0 m minimum
  
Adjacent to commercial zone:
  Add 0.5 m to side setback facing commercial

Lot area ≥ 200 sqm:
  Floor Area Ratio (FAR) typically ≤ 0.7
  
Lot area < 100 sqm:
  Side setbacks reducible to 1.0 m (consult local authority)

Building height limits (residential):
  ≤ 4 floors: no special height restriction (within structural)
  > 4 floors: requires special permit + larger setbacks
```

#### §09.5.3 Setback Verification Algorithm

```python
def verify_setbacks(lot_polygon, building_footprint, brief):
    """
    Returns: dict {side: {'actual': float, 'required': float, 'comply': bool}}
    """
    setback_required = {
        'front': 4.0,
        'rear': 2.0,
        'left': 2.0,
        'right': 2.0
    }
    
    # Determine "front" by brief.front_orientation
    # Project building edges onto lot boundary
    # Calculate perpendicular distance per side
    
    results = {}
    for side, required_m in setback_required.items():
        actual_m = calculate_perpendicular_distance(
            lot_polygon, building_footprint, side
        )
        results[side] = {
            'actual': actual_m,
            'required': required_m,
            'comply': actual_m >= required_m
        }
    
    return results
```

#### §09.5.4 Drawing Style

```
Lot boundary: 
   Line weight: 1.0 mm (thickest in drawing)
   Double hatch outside boundary: 45° crosshatch pattern, 20mm spacing

Building footprint:
   Line weight: 0.7 mm
   Hatch inside: light stippled, low density

Setback lines:
   Dashed, line weight 0.35 mm
   Color: red (color 1)
   Annotation at each line: dimension + "FRONT/REAR/SIDE SETBACK"

Driveway:
   Stippled fill or light hatching
   Width: 3.0 m default (single car), 6.0 m (double)

Adjacent property:
   Light dashed line outside lot
   Text label: "Adjacent Property" or "ที่ดินข้างเคียง"
```

### §09.6 A6 Building Section Conventions

#### §09.6.1 Section Plane Definition

```
Every section MUST have:
1. A SectionLine on A1 Floor Plan with:
   - Two endpoints inside or just outside building outline
   - View direction indicator (filled triangle on one side)
   - Section letter (A, B, C, ...) at both endpoints in circle bubble

2. The section line creates a vertical cutting plane through all floors.

Standard sections:
   Section A-A: Longitudinal (parallel to longest building axis)
   Section B-B: Transverse (perpendicular to A-A)
   
   Place A-A through the kitchen/living area
   Place B-B through the stair (always cuts through stair)
```

#### §09.6.2 What Gets Drawn in Section

```
ON the cutting plane (cut surfaces):
  - Walls intersected: thick outline + hatch pattern
    (concrete: diagonal lines; masonry: brick pattern)
  - Floor slabs: solid black or hatched horizontal band
  - Beams cut through: shown in profile
  - Foundation cross-section
  - Ground line as thick continuous

BEYOND the cutting plane (visible projection):
  - Walls/doors/windows visible: thin outline, no hatch
  - Stair flights: thin outline
  - Roof structure: schematic rafters/trusses

NOT shown:
  - Furniture
  - Finishes/textures (Level 3)
  - Adjacent buildings
```

#### §09.6.3 Annotation Requirements

```
Every floor level must have:
   ▽ +X.XX m  (triangular marker + elevation)

Every room cut through must have:
   ceiling height arrow: ↕ 2.70 m (vertical double-arrow with dim)

Every wall cut must have:
   thickness arrow: ↔ 200 mm

Ground line:
   ▒▒▒▒▒▒  (hatched indicating ground)
   Label: "Existing Grade" or "Ground Line"

Foundation:
   Cross-section visible below ground
   Depth callout: "Foundation depth -1.50 m"
```

#### §09.6.4 Section Marker on A1 Floor Plan

```
On A1, draw the section line with:
   Layer: A-SECT-MARK
   Linetype: PHANTOM or DASHED2
   Bubble at each end:
      Circle Ø 8mm (sheet)
      Letter inside (A, B, C, ...)
      Arrow on viewing side (solid filled triangle)
   
   Example: 
        ┌───┐                                ┌───┐
        │ A │═══════════════════════════════│ A │
        └───┘  ▲                              └───┘
              section direction
```

### §09.7 A7 Roof Plan Conventions

#### §09.7.1 Roof Type Geometry

```
Gable roof (most common Thai residential):
   - Ridge line along longest axis
   - Two slopes meeting at ridge
   - Eaves on both long sides
   - Gable walls on short sides

Hip roof:
   - Ridge line (shorter than building length)
   - Four slopes meeting at ridge + hip lines at corners
   - Eaves all 4 sides

Flat roof:
   - Single nearly-flat surface (slope 1:50 to 1:100 for drainage)
   - Drainage to scuppers or internal drains
   - Parapet walls around perimeter

Shed (mono-pitch):
   - Single slope from high side to low side
   - Eave on low side
   - Wall extension on high side

Mansard (less common in Thailand):
   - Steep lower slope + flat top
   - Two slope angles per side
```

#### §09.7.2 Slope Notation

```
Slope ratio format:
   1:3        (vertical rise : horizontal run)
   33%        (alternative percentage)
   18.4°      (alternative degree, less common)

Choose ONE notation per project. Default: 1:N format.

Arrow placement:
   - One arrow per slope
   - Arrow points DOWN-SLOPE
   - Arrow positioned mid-slope, not at edges
   - Label adjacent: "1:3" with text height 3.5mm sheet

Roof type → default slope:
   Gable, residential:   1:3 to 1:2 (steep enough for tile)
   Hip, residential:     1:3 typical
   Flat (drained):       1:100 minimum (almost flat)
   Shed:                 1:6 to 1:3
```

#### §09.7.3 Drainage Convention

```
Downspout (DS) symbol:
   Filled circle, diameter 200mm (model space at 1:50)
   Label "DS" adjacent
   Place at LOW POINTS of each slope's eave line

Downspout count:
   Minimum 2 per roof (one at each end)
   For long facades > 12m: add intermediate downspout

Gutter:
   Implicit along eave line (no separate drawing)
   Note in legend: "Gutter type: half-round PVC Ø100mm"

Drainage flow direction:
   Arrow along eave line pointing toward downspout
   Layer: A-ROOF-DRAIN
```

#### §09.7.4 Solar Zone Marking

```
If brief.solar = true:
   Identify south-facing slope(s):
      - Roof slope where azimuth ∈ [135°, 225°] (S facing)
      - Slope > 15° (not too flat)
   
   Solar zone polygon:
      Layer: A-ROOF-SOLR
      Fill: light yellow (color 2) at 30% transparency
      Outline: dashed
      Label: "SOLAR PANEL ZONE - X m²"
   
   Minimum zone area: 6 m² (≈ 1 kW system)
   Default zone: south-facing slope, offset 500mm from edges
```

### §09.8 C4 Foundation Plan Conventions

#### §09.8.1 Footing Geometry

```
Spread footing (default residential):
   Square: side = sqrt(load / soil_capacity)
   Rectangular: when column has moment, longer dimension perpendicular
   
   Minimum size: 1.0 × 1.0 m (residential minimum)
   Standard sizes (snap to): 1.0, 1.2, 1.5, 1.8, 2.0, 2.5, 3.0 m

Pile foundation (deep soil / heavy load):
   Pile diameter: 200, 250, 300, 350, 400, 500 mm
   Pile arrangement under column:
      1 column → 1, 2, 3, 4, 6, 9 piles (in standard groups)
   Cap above pile group: rectangular cap with rebar
```

#### §09.8.2 Footing Tag Convention

```
Numbering:
   F1, F2, F3, ... per UNIQUE footing size
   Multiple columns with same load → same tag
   
   Example:
      4 corner columns load 30 kN → all tagged "F1"
      2 middle columns load 50 kN → all tagged "F2"

Tag position:
   Centered on footing rectangle
   Text height: 5mm sheet (larger than dimensions)
   Color: white/black (color 7)

Footing schedule table:
   Columns: Tag | Size (W×L) | Depth | Rebar | Quantity
   Place at bottom of sheet OR on separate sheet if many types
```

#### §09.8.3 Grade Beam Convention

```
Grade beams connect footings at ground level.

Default size: 250 × 400 mm (W × H)
Default rebar: 4-DB16 main + DB10 @ 200mm stirrups

Drawing:
   Layer: C-FOUN-GRBM
   Linetype: DASHED
   Centerline between footings
   
   At footing junction: solid line continuation into footing
```

#### §09.8.4 Soil Information Block

```
Every Foundation Plan MUST include a prominent text block:

   SOIL ASSUMPTIONS:
   ─────────────────────────────
   Type:               Bangkok soft clay (default)
   Bearing capacity:   8 t/m²
   Foundation depth:   1.5 m below FFL
   Water table:        approximately -2.0 m
   
   NOTE: Verify with geotechnical report before excavation.

If brief overrides soil type → update accordingly.
If no override → use Bangkok default + add warning.
```

#### §09.8.5 Engineer Notes (Mandatory)

```
Every Foundation Plan MUST include:

   ENGINEER NOTES:
   ─────────────────────────────
   1. Foundation requires structural engineer supervision.
   2. Verify soil bearing capacity with on-site test.
   3. All rebar lap lengths per ACI 318 / TIS 1301.
   4. Concrete cover: 50mm (below grade), 40mm (above grade).
   5. Foundation walls waterproofed below grade.
   6. Compact subgrade before footing pour.

These are caveats; engineer-of-record adjusts as needed.
```

---

## §14 Addendum — New Acceptance Criteria

### §14.6 X3 Site Plan Acceptance

```
☐ Lot boundary closed polygon with dimensions
☐ Building footprint correctly positioned
☐ All 4 setbacks dimensioned with value labels
☐ Setback compliance table with PASS/FAIL per side
☐ At least 1 setback at minimum value (verifies algorithm)
☐ Driveway connecting public road to building
☐ Compass north arrow visible (large, top-right)
☐ Adjacent property labels on all 4 sides
☐ At least 3 utility symbols (water, electric, sewer)
☐ Compliance note referencing Building Control Act
☐ Floor Area Ratio calculated
☐ Title block + audit tag
☐ Scale label correct (1:100 or 1:200)
☐ No mojibake in any text
```

### §14.7 A6 Building Section Acceptance

```
☐ At least 2 section sheets generated (A-A + B-B)
☐ Section line marker on A1 Floor Plan (matching letter)
☐ Section letter visible at both endpoints
☐ View direction arrow on section line
☐ All floors visible (matching brief.floor_count)
☐ Floor level labels (FFL) at every floor
☐ Ceiling height labels per room cut
☐ Wall thickness shown for cut walls
☐ Floor slab thickness visible
☐ Ground line at appropriate elevation
☐ Foundation cross-section below ground line
☐ Roof structure schematic at top
☐ At least 1 stair visible in B-B section
☐ Title block + audit tag
☐ Scale label (1:50 default)
☐ No mojibake
```

### §14.8 A7 Roof Plan Acceptance

```
☐ Roof outline matches building footprint + eaves
☐ Roof type clear (gable/hip/flat/shed identifiable)
☐ Slope direction arrows on each slope
☐ Slope ratio labeled per arrow
☐ Ridge lines drawn (if pitched roof)
☐ Hip + valley lines (if hip roof)
☐ Eave lines drawn
☐ At least 2 downspouts marked
☐ Material specified in legend or note
☐ Solar zone if brief flagged solar
☐ North arrow visible
☐ Title block + audit tag
☐ Scale label (1:50 default)
☐ No mojibake
```

### §14.9 C4 Foundation Plan Acceptance

```
☐ All column positions shown
☐ Each column has footing assigned
☐ Footing tags consistent (same size → same tag)
☐ Footing dimensions labeled
☐ Footing schedule table present
☐ Schedule columns: Tag, Size, Depth, Rebar, Quantity
☐ Grade beam connections between footings
☐ Grade beam dimensions noted
☐ Soil type referenced
☐ Bearing capacity stated
☐ Foundation depth labeled
☐ Engineer notes block present (mandatory caveats)
☐ Structural grid visible (matching A1)
☐ Title block + audit tag
☐ Scale label (1:50 or 1:100)
☐ No mojibake
☐ Numbers consistent with C1 + C2
```

---

## §14.10 Cross-Document Consistency Checks

When all 4 new documents generated, verify:

```
A1 ↔ X3:   Building footprint identical
A1 ↔ A6:   Section line position matches; floor heights identical
A1 ↔ A7:   Top floor outline drives roof outline
A1 ↔ C4:   Column grid identical
A6 ↔ C1:   Foundation depth + structure consistent
A6 ↔ C4:   Foundation cross-section in A6 matches C4 plan
A7 ↔ A6:   Roof slope direction visible in both
C4 ↔ C1:   Footing sizes derive from column loads in C1
C4 ↔ C2:   Rebar in C4 schedule matches C2 master schedule
X3 ↔ A2:   Building elevations face correct direction per orientation
```

All cross-references = automated test (per Test Handoff File 02).

---

## End of BIM Convention Addendum v1.1

```
This addendum extends v1.0 with conventions for 4 new documents.
Once integrated into main convention file, this addendum may be archived.
```

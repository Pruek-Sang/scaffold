# SCAFFOLD Document Catalog — Addendum v2.0

**Document:** `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG_ADDENDUM_v2.md`
**Created:** 2026-05-20
**Status:** LOCKED — adds 4 documents to v1.0 (17 → 21 documents)
**Supersedes:** Nothing in v1.0; this is purely additive
**Audience:** Implementer of new document generators

---

## How to Use This Addendum

```
This file ADDS new sections to the original DOCUMENT_CATALOG.md.

Insertion points:
- §4 Architecture Documents — append §4.6 (A6) + §4.7 (A7)
- §7 Civil Documents — append §7.4 (C4)
- §8 Cross-Discipline Documents — append §8.3 (X3)

Once integrated, total catalog grows from 2,244 → ~3,500 lines.
```

---

## §4.6 — A6 Building Sections (PDF)

### Purpose
2D vertical cut through the building, showing wall + floor + roof construction.
Critical for engineer-of-record signoff and Thai building permit submission.

### Audience
- Engineer (review structural depth + connections)
- Contractor (build per section details)
- Permit reviewer (verify height + setback compliance)

### Trigger
Regenerate when ANY of:
- Floor heights change
- Wall thickness or composition changes
- Roof slope or structure changes
- Foundation depth changes
- A6-relevant edit on A1 floor plan

### Model Inputs
```python
Required:
- Building.floors[]
- Wall[] (height, thickness, type)
- Floor.z_top_mm, Floor.z_bottom_mm, Floor.slab_thickness_mm
- Roof structure (Stair.from_floor → highest)
- Foundation depth (from C4 if available)
- 1 or more SectionLine objects:
    section_id: str           # "A-A", "B-B"
    start_point: Point2D      # cut line start
    end_point: Point2D        # cut line end
    view_direction: str       # "looking_east" / "looking_north" / etc.
```

### Calculations
```python
# For each SectionLine:
1. Determine the cut plane: vertical plane through start_point → end_point
2. Compute intersections with all walls/floors/roof on each floor
3. Project intersected geometry onto section plane
4. Add labels at each floor level (FFL +X.XX)
5. Add wall thickness annotations
6. Add ceiling height annotations per room
```

### Structure

```
Sheet 1 per section (typically 2 sheets: A-A + B-B):
┌─────────────────────────────────────────────────────────────┐
│ [Header block — common §3.1]                                │
│ Drawing Title: SECTION A-A                                  │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│         ROOF STRUCTURE                                      │
│         ┌─────────────────────────────────┐                 │
│         │     ▲ slope arrow with ratio   │                 │
│         │   /                             │                 │
│         │  /                              │                 │
│         │ /            FFL +6.40 m       │                 │
│         ├──────────────────────────────────┤                │
│         │                                  │                │
│         │   FLOOR 2 SPACE                  │                │
│         │   ceiling height 2.70 m          │                │
│         │                                  │                │
│         │              FFL +3.20 m         │                │
│         ├──────────────────────────────────┤                │
│         │   slab thickness 150 mm          │                │
│         │                                  │                │
│         │   GROUND FLOOR SPACE             │                │
│         │   ceiling height 2.70 m          │                │
│         │                                  │                │
│         │              FFL +0.00 m         │                │
│         ├──────────────────────────────────┤                │
│         │   ▒▒▒ Ground line ▒▒▒           │                │
│         │   Foundation depth -1.50 m       │                │
│         │   ┌──────────┐                  │                │
│         │   │ footing  │                   │                │
│         │   └──────────┘                  │                │
│         └──────────────────────────────────┘                │
│                                                             │
│  Reference to plan: A1 (Section line shown there)           │
│                                                             │
│  Scale: 1:50    Drawing: A-301                              │
├─────────────────────────────────────────────────────────────┤
│ [Footer block — common §3.4]                                │
└─────────────────────────────────────────────────────────────┘
```

### Drawing Rendering Rules
- **Cut surfaces** (intersected by section plane):
  - Walls: thick outline + hatch pattern (concrete or masonry)
  - Floors: slab as filled rectangle
  - Foundation: cross-section view of footing
- **Visible surfaces** (beyond cut plane):
  - Wall: thin outline (no hatch)
  - Visible doors/windows on far wall: shown as outline
- **Above-ground line:** dashed
- **Below-ground line:** solid
- **Annotations:**
  - FFL labels at every floor (triangular marker ▽ + elevation in m)
  - Ceiling height arrows (↕ with dimension)
  - Wall thickness arrows
  - Room labels (in section, between floor + ceiling)

### Standards
- วสท. 1018-2557 (architectural drawing conventions)
- NCS A-301 series (Section drawings)
- AIA Standard Architectural Drawing List (Section views)
- ISO 128 (general drawing principles)

### Output Spec

```python
filename = f"A6_section_{section_id}_{project_id_short}.pdf"
# e.g., "A6_section_A-A_proj123.pdf"

paper_size = "A3"  # landscape orientation
scale = "1:50"  # default; 1:100 for buildings > 20m
page_count = 1 per section (typically 2 total: A-A + B-B)
mime_type = "application/pdf"

metadata:
  audit_tag: SCAFFOLD-RUN:proj:v:run:exp
  section_id: "A-A"
  scale: "1:50"
  cut_through_floors: [1, 2]  # which floors are cut
```

### Acceptance Criteria
```
☐ At least 2 sections generated: A-A + B-B
☐ Section line marker visible on A1 Floor Plan
☐ Every floor's FFL labeled
☐ Wall thickness shown for cut walls
☐ Floor slab thickness shown
☐ Ceiling height labeled per room
☐ Ground line at FFL ±0.00 (or appropriate)
☐ Foundation cross-section visible below ground
☐ Roof slope shown
☐ Title block + audit tag
☐ Scale label matches actual drawing scale
☐ No mojibake
☐ Opens in browser PDF preview without errors
```

### Failure Modes
- Section line crosses no rooms → fallback to default longitudinal cut
- Section requires data missing from spec → mark as PRELIMINARY with note
- Multi-floor section: ensure floor level markers align (FFL stacking)

### Cross-References
- A1: shows section line marker (A-A symbol + arrow)
- A2: elevations use same building outline
- C1: structural data drives foundation cross-section in A6
- C4: foundation plan provides footing data

---

## §4.7 — A7 Roof Plan (PDF)

### Purpose
Plan view of roof from above. Shows slopes, drainage, materials, roof penetrations.

### Audience
- Owner (visualize roof appearance)
- Contractor (set rafters/trusses)
- Engineer (verify structural support for roof loads)
- Solar installer (panel zone placement)

### Trigger
Regenerate when:
- Building footprint changes
- Roof type changes (gable, hip, flat, mansard)
- Solar provision flag changes in brief
- Skylight added/removed

### Model Inputs
```python
Required:
- Building.floors[-1] (top floor) — defines roof outline
- RoofConfig:
    roof_type: Literal["gable", "hip", "flat", "shed", "mansard"]
    slope_ratio: float          # e.g., 0.33 (1:3 slope)
    eave_overhang_mm: int       # default 600 mm
    material: str               # "tile", "metal_seam", "concrete"
    drainage_type: str          # "gutter_downspout", "scupper", "internal"
    
Optional:
- Solar zones (if brief flagged solar)
- Skylight positions
- HVAC roof units (out of scope MVP; placeholder)
```

### Calculations
```python
1. Roof outline = top_floor.exterior_outline + eave_overhang offset
2. For pitched roofs:
   - Compute ridge line (highest point)
   - Compute valley lines (where two slopes meet inward)
   - Compute hip lines (where two slopes meet outward)
3. Determine drainage flow direction per slope
4. Place downspouts at low points
5. Solar zone optimization: prefer south-facing slopes at >30° from north
```

### Structure

```
Sheet 1:
┌─────────────────────────────────────────────────────────────┐
│ [Header block]                                              │
│ Drawing Title: ROOF PLAN                                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│   ┌─────────────────────────────────────────┐               │
│   │                                          │               │
│   │ ┌──────────────────────────────────────┐│               │
│   │ │           ─────RIDGE─────             ││               │
│   │ │         ↗ slope 1:3            ↖     ││               │
│   │ │       ↗                          ↖   ││               │
│   │ │     ↗                              ↖ ││               │
│   │ │   ↗                                  ↖│               │
│   │ │ ●─────────────────────────────────────●               │
│   │ │ DS         Eaves @ +6.40 m         DS │               │
│   │ └──────────────────────────────────────┘│               │
│   │     ●●● Solar panel zone (south)         │               │
│   │                                          │               │
│   │   ☆ Skylight (if applicable)             │               │
│   │                                          │               │
│   └─────────────────────────────────────────┘               │
│                                                             │
│   LEGEND:                                                   │
│   ── Ridge line                                             │
│   ── Eave line                                              │
│   ●  Downspout (DS)                                         │
│   ↗  Slope direction with ratio                             │
│                                                             │
│   ROOF NOTES:                                               │
│   - Material: concrete tile, slope 1:3                      │
│   - Underlay: bitumen membrane                              │
│   - Drainage: gutter + downspout (2 per facade)             │
│   - Solar zone: 12 m² south-facing                          │
│                                                             │
│  N↑   Scale: 1:50    Drawing: A-103                         │
├─────────────────────────────────────────────────────────────┤
│ [Footer block]                                              │
└─────────────────────────────────────────────────────────────┘
```

### Drawing Rendering Rules
- **Roof outline:** solid bold line
- **Ridge:** thick solid line
- **Valleys/hips:** thin solid line  
- **Slope direction arrows:** offset 1m from edge, pointing down-slope
- **Slope ratio:** labeled next to arrow (1:3 or 30°)
- **Downspouts:** small filled circles at low points
- **Solar zones:** shaded polygon (if applicable)
- **Skylights:** dashed rectangle with diagonal cross
- **North arrow:** top-right
- **Material legend:** bottom-left, listed elements

### Standards
- วสท. 1018-2557 (architectural conventions)
- NCS A-103 (Roof Plan numbering)
- Thai Building Control Act (roof height limits)

### Output Spec

```python
filename = f"A7_roof_plan_{project_id_short}.pdf"
paper_size = "A3"
scale = "1:50"
mime_type = "application/pdf"

metadata:
  audit_tag: SCAFFOLD-RUN:...
  roof_type: "gable"
  total_roof_area_sqm: float
  solar_zone_area_sqm: float (if applicable)
```

### Acceptance Criteria
```
☐ Roof outline matches building footprint + eaves
☐ Slope direction arrows visible on each slope
☐ Slope ratio labeled per arrow (e.g., 1:3)
☐ Ridge/valley/hip lines distinguishable
☐ Downspout locations marked
☐ Material specified in note
☐ Solar zone shown if brief flagged solar
☐ North arrow visible
☐ Title block + audit tag
☐ Scale label matches
☐ No mojibake
```

### Failure Modes
- Flat roof: omit ridge/valley; show drainage slope arrows only
- Complex roof (>4 slopes): default to schematic representation
- Brief doesn't specify roof type → default to "gable"

### Cross-References
- A1: top floor outline drives roof footprint
- A2: elevations show roof profile (ridge/eaves visible)
- A6: section cuts through roof structure
- C1: roof loads feed structural calc

---

## §7.4 — C4 Foundation Plan (PDF)

### Purpose
Plan view of foundation system. Shows footings, grade beams, foundation walls, soil information.
Critical for engineer signoff and construction.

### Audience
- Engineer (signoff on foundation adequacy)
- Contractor (excavation + footing layout)
- Structural inspector (Thai permit + on-site verification)

### Trigger
Regenerate when:
- Column grid changes (C1 calc result)
- Building footprint changes
- Floor count changes (load implications)
- Soil type override (engineer manual override)

### Model Inputs
```python
Required:
- Building footprint
- Column positions from structural calc (C1)
- Loads at each column (from C1)
- Soil type (default: "Bangkok soft clay")
- Foundation system type:
    "spread_footing" | "pile_foundation" | "raft" | "combined"

Computed:
- Footing sizes (based on column load + soil bearing capacity)
- Pile schedule (if pile foundation)
- Grade beam connections
```

### Calculations
```python
For spread footing (most residential):
   For each column:
       column_load = sum of (loads * tributary_area)  # from C1
       footing_area = column_load / soil_bearing_capacity
       footing_width = sqrt(footing_area)  # for square footing
       footing_depth = compute_depth_per_code()
       
For pile foundation (deep soil or heavy load):
   pile_count_per_column = column_load / pile_capacity
   pile_arrangement = compute_pile_group_layout(count)

Default soil bearing assumptions:
   Bangkok soft clay:     8 t/m²
   Stiff clay:            15 t/m²
   Dense sand:            25 t/m²
```

### Structure

```
Sheet 1 (per project):
┌─────────────────────────────────────────────────────────────┐
│ [Header block]                                              │
│ Drawing Title: FOUNDATION PLAN                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│        A         B         C         D                      │
│   1 ┌─────────────────────────────────────────┐             │
│     │ F1    F2    F2    F2    F1           1│              │
│     │ ▣────▣────▣────▣────▣                  │              │
│     │ │ Grade beam (250×400 RC)              │              │
│     │ ▣                                  ▣  │              │
│     │ │                                      │              │
│   2 │ ▣  F2                          F2  ▣   │              │
│     │ │  ▣                              ▣  │              │
│     │ │                                      │              │
│     │ ▣                                  ▣  │              │
│   3 │ │  F1                          F1   │  │              │
│     │ ▣─────────────────────────────────▣   │              │
│     └─────────────────────────────────────────┘             │
│                                                             │
│   FOOTING SCHEDULE:                                         │
│   ┌─────┬────────┬───────────┬──────────────┐               │
│   │ Tag │ Size   │ Depth     │ Rebar        │               │
│   ├─────┼────────┼───────────┼──────────────┤               │
│   │ F1  │ 1.5×1.5│ 0.5m     │ DB16 @ 200mm │               │
│   │ F2  │ 2.0×2.0│ 0.6m     │ DB20 @ 150mm │               │
│   └─────┴────────┴───────────┴──────────────┘               │
│                                                             │
│   SOIL ASSUMPTIONS:                                         │
│   - Type: Bangkok soft clay                                 │
│   - Bearing capacity: 8 t/m²                                │
│   - Foundation depth: 1.5 m below FFL                       │
│                                                             │
│   GRADE BEAM:                                               │
│   - Size: 250×400 mm                                        │
│   - Rebar: 4-DB16 + DB10 @ 200mm stirrups                   │
│                                                             │
│   ENGINEER NOTES:                                           │
│   - Verify soil with geotechnical report before excavation │
│   - Foundation works require engineer supervision           │
│                                                             │
│  N↑   Scale: 1:50    Drawing: S-100 (C4)                    │
├─────────────────────────────────────────────────────────────┤
│ [Footer block]                                              │
└─────────────────────────────────────────────────────────────┘
```

### Drawing Rendering Rules
- **Footings:** filled square/rectangle on layer C-FOUN
- **Footing tag** (F1, F2, ...): centered on footing
- **Grade beams:** dashed line connecting footings
- **Column position above:** small "×" or "+" marker at footing center
- **Grid lines:** thin center linetype showing column grid
- **Depth callout:** annotation below or beside footing
- **Section markers:** if showing footing cross-sections at bottom of sheet
- **Schedule table:** at bottom or side, tabular format
- **Soil assumptions box:** prominent text block
- **Engineer notes:** caveats + supervision requirements

### Standards
- ACI 318 / TIS 1301 (reinforced concrete)
- วสท. 1015-2547 (RC design)
- วสท. 1018-2557 (residential)
- Thai Building Control Act (foundation depth + bearing)

### Output Spec

```python
filename = f"C4_foundation_plan_{project_id_short}.pdf"
paper_size = "A3"
scale = "1:50"
mime_type = "application/pdf"

metadata:
  audit_tag: SCAFFOLD-RUN:...
  foundation_system: "spread_footing"
  soil_type: "Bangkok soft clay"
  footing_count: int
  pile_count: int (if applicable)
```

### Acceptance Criteria
```
☐ Foundation plan shows all column positions
☐ Each column has associated footing tag
☐ Footing schedule lists all unique footing types
☐ Footing sizes consistent with C1 load calculations
☐ Soil type + bearing capacity referenced
☐ Foundation depth specified
☐ Grade beam dimensions + rebar specified
☐ Engineer supervision note included
☐ Scale label correct
☐ Audit tag present
☐ No mojibake
☐ Numbers match C1/C2 cross-reference
```

### Failure Modes
- C1 calc not yet produced → mark C4 as PRELIMINARY pending C1
- Soil type unknown → default Bangkok clay + add prominent warning
- Engineer override needed → flag for review with calc gap

### Cross-References
- C1: column loads feed footing sizing
- C2: rebar schedule references footing rebar (DB sizes)
- C3: load combinations validate worst-case footing load
- A1: column grid alignment
- A6: cross-section shows footing in vertical view

---

## §8.3 — X3 Site Plan (PDF)

### Purpose
Lot-level drawing showing building position relative to property boundaries.
Required for Thai Building Permit submission.

### Audience
- Permit reviewer (verify setbacks per Building Control Act)
- Owner (visualize building on lot)
- Contractor (mark out building corners on site)
- Engineer (review utility connections)

### Trigger
Regenerate when:
- Building footprint changes
- Lot dimensions change (rare; from brief)
- Brief orientation changes (north-facing → east-facing, etc.)
- Setback regulations change (rare)

### Model Inputs
```python
Required:
- Lot polygon (from brief.land_area_sqw → rectangular default)
- Building footprint (from A1 floor plan, Ground level)
- brief.front_orientation: "north" | "east" | "south" | "west" | etc.
- Thai Building Control Act setbacks (zone-dependent):
    - Front setback: typically 4 m
    - Rear setback: typically 2 m
    - Side setbacks: typically 2 m (low-rise residential)

Optional:
- Driveway from public road (default: front-facing)
- Trees / existing features (if known)
- Utility connection points (water, electric, sewer)
```

### Calculations
```python
1. Lot polygon: from brief.land_area_sqw, default rectangular shape
   land_area_m2 = brief.land_area_sqw * 4
   default_lot_aspect = 1.4  # length:width 1.4:1 (common Thai residential)
   lot_width = sqrt(land_area_m2 / default_lot_aspect)
   lot_length = lot_width * default_lot_aspect

2. Building footprint position:
   - Front face aligned to front setback line + brief.front_orientation
   - Sides equidistant (centered between side setbacks)
   - Rear setback measured from back of building

3. Verify all setbacks ≥ legal minimum
   If any setback < minimum: ERROR + flag

4. Driveway path: from front setback line to building's main entrance
```

### Structure

```
Sheet 1:
┌─────────────────────────────────────────────────────────────┐
│ [Header block]                                              │
│ Drawing Title: SITE PLAN                                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│             ║ Adjacent Property ║                           │
│   ┌─────────────────────────────────────────┐               │
│   │                                          │               │
│   │   Lot 123, 50 sq.wah (200 m²)            │               │
│   │   ←──────20.0 m──────→                  │               │
│   │ ↑                                        │ ↑             │
│   │ │  Rear setback 2.0 m                    │ │             │
│   │ │  ┌──────────────────────────┐         │10.0           │
│   │ 2 │                            │ 2       │m              │
│   │ . │     BUILDING               │ .       │ │             │
│   │ 0 │     14.0 × 10.0 m          │ 0       │ │             │
│   │   │     ground floor area:      │ m       │ │             │
│   │   │     140 m²                  │         │ │             │
│   │   │                            │         │ │             │
│   │   └──────────────────────────┘         │ │             │
│   │ │  Front setback 4.0 m                    │ │             │
│   │ ↓                                        │ ↓             │
│   │     ───── Driveway ─────                 │               │
│   │     ←──────20.0 m──────→                 │               │
│   └─────────────────────────────────────────┘               │
│             ║ Public Road (Front) ║                          │
│                                                             │
│   SETBACK COMPLIANCE:                                       │
│   ┌────────┬─────────┬───────────┬────────────┐             │
│   │ Side   │ Actual  │ Required  │ Status     │             │
│   ├────────┼─────────┼───────────┼────────────┤             │
│   │ Front  │ 4.0 m   │ 4.0 m min │ ✓ COMPLY  │             │
│   │ Rear   │ 2.0 m   │ 2.0 m min │ ✓ COMPLY  │             │
│   │ Left   │ 2.0 m   │ 2.0 m min │ ✓ COMPLY  │             │
│   │ Right  │ 2.0 m   │ 2.0 m min │ ✓ COMPLY  │             │
│   └────────┴─────────┴───────────┴────────────┘             │
│                                                             │
│   UTILITIES:                                                │
│   ⬢ Water meter (front)                                     │
│   ⚡ Electric meter (front)                                  │
│   ⬇ Sewer connection (front, near public road)              │
│                                                             │
│   COMPLIANCE NOTES:                                         │
│   - Building Control Act B.E. 2522 setbacks verified        │
│   - Floor Area Ratio: 70% (140/200) — within typical limit │
│   - Building height: 6.40 m (within residential limits)     │
│                                                             │
│  N↑   Scale: 1:200    Drawing: X-3 (Site Plan)              │
├─────────────────────────────────────────────────────────────┤
│ [Footer block]                                              │
└─────────────────────────────────────────────────────────────┘
```

### Drawing Rendering Rules
- **Lot boundary:** thick solid line + double hatch outside
- **Building footprint:** thick filled outline (matching A1)
- **Setback dimensions:** dimension lines from lot edge to building face
- **Driveway:** light hatching or stippled fill
- **North arrow:** large, top-right
- **Compass orientation:** building front clearly labeled
- **Adjacent properties:** light line + label
- **Utility symbols:** small icons with description
- **Compliance table:** prominent, easy to scan
- **Scale:** typically 1:100 (small lot) to 1:200 (large lot)

### Standards
- Building Control Act B.E. 2522 (Thailand setback regulations)
- Ministerial Regulation on Building Setbacks
- วสท. 1018-2557

### Output Spec

```python
filename = f"X3_site_plan_{project_id_short}.pdf"
paper_size = "A3"
scale = "1:100" or "1:200"
mime_type = "application/pdf"

metadata:
  audit_tag: SCAFFOLD-RUN:...
  lot_area_sqm: float
  building_footprint_sqm: float
  far_ratio: float (Floor Area Ratio)
  setback_compliance: dict {front, rear, left, right: bool}
```

### Acceptance Criteria
```
☐ Lot boundary shown with dimensions
☐ Building footprint correctly positioned
☐ All 4 setbacks dimensioned + labeled
☐ Setback compliance table with PASS/FAIL per side
☐ Driveway from public road shown
☐ Compass north arrow
☐ Adjacent properties indicated
☐ Utility connection points marked
☐ Floor Area Ratio noted
☐ Building height noted
☐ Title block + audit tag
☐ Scale label correct
☐ No mojibake
☐ Compliance verification per Thai law
```

### Failure Modes
- Brief land_area too small for building + setbacks → ERROR with diagnostic
- Setback < legal minimum → FAIL + clear message ("rear setback 1.5m < 2m required")
- Adjacent property data unknown → use schematic "Adjacent" labels
- Title Deed integration not available → use lot polygon from brief

### Cross-References
- A1: building footprint
- Brief: orientation + land area
- X1 Project Summary: links to X3 for site context
- X2 Validation Report: confirms setback compliance

---

## Summary: Catalog Growth

| Discipline | v1.0 docs | v1.1 docs | Added |
|---|---|---|---|
| Architecture (A) | 5 | 7 | +A6 Section, +A7 Roof |
| Electrical (E) | 5 | 5 | — |
| Civil (C) | 3 | 4 | +C4 Foundation |
| Sanitary (S) | 3 | 3 | — |
| Cross-Discipline (X) | 2 | 3 | +X3 Site Plan |
| **Total** | **18** | **22** | **+4** |

(Note: original catalog says 17, but X1+X2 = 2 cross-disc; actual is 18.
After expansion: 22 docs total.)

### Implementation Priority

```
Implementation order recommended:
1. X3 Site Plan       (simpler; geometric from brief)
2. A7 Roof Plan       (moderate; depends on Building.floors[-1])
3. C4 Foundation Plan (moderate; depends on C1 structural calc)
4. A6 Building Sections (most complex; requires cut-plane geometry)

Total implementation effort: ~3-4 weeks for all 4 documents.
```

---

## End of Addendum v2.0

```
This file MUST be merged into the original SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md
to form v2.0 of that catalog.

When integration is complete, this addendum may be archived.
```

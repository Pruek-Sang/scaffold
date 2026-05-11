# SCAFFOLD Document Catalog

> **Purpose:** Full specification for all 17 documents that SCAFFOLD generates from a BIM model.
> **Companion to:** `SCAFFOLD_AI_COMMAND_GUIDE.md` (how AI creates the model) + `SCAFFOLD_ENGINEER_HANDOFF.md` (how documents reach the engineer)
> **Reference:** `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (architecture) + `SCAFFOLD_01_formula_registry.txt` (calculations) + `SCAFFOLD_02_document_engine_spec.txt` (legacy v0.1)
> **Version:** 1.0 (2026-05)
> **Audience:** AI agents implementing document generation, backend engineers, technical reviewers

---

## Table of Contents

```
0. How to Read This Catalog
1. Document Philosophy (5 principles)
2. Catalog Overview (17 documents at a glance)
3. Common Patterns (apply to every document)
4. Architecture Documents (5)
5. Electrical Documents (5)
6. Sanitary Documents (4)
7. Civil/Structural Documents (4)
8. Cross-Discipline Documents (3)
9. Project Packages (3 audience bundles)
10. Document Generation Pipeline
11. AutoLISP Bridge Specification
12. Versioning & Audit
13. Standards Reference Index
```

---

## 0. How to Read This Catalog

Every document spec follows the same template:

```
Document name (format · audience · standard)
├─ Purpose          What problem this document solves
├─ Audience         Who reads it (Owner/Engineer/Contractor)
├─ Trigger          When it's regenerated
├─ Model inputs     What objects/properties from BimModel are required
├─ Calculations     Which formulas from formula_registry are invoked
├─ Structure        Section-by-section content layout
├─ Visual sample    ASCII or table mockup
├─ Standards        วสท. / TIS / ASCE / ACI references
├─ Output spec      Exact file format, page size, naming
├─ Edge cases       What happens when data is incomplete
└─ Generator        Backend module that produces it
```

**For AI agents:** When you implement document generation, read the relevant doc spec end-to-end before writing any code. Each spec is self-contained.

**For human developers:** Use the "Generator" line to find which backend module handles each document. Specs are kept in sync with code via `pre-commit` hook.

---

## 1. Document Philosophy

### 1.1 Five Principles

These principles are absolute. Violating any of them breaks the BIM-native promise.

#### Principle 1: Document = View, never source

```
WRONG: User edits PDF → save → generate model from PDF
RIGHT: User edits Model → regenerate PDF (PDF is read-only)
```

Every document has a `source_run_id` — the model state that produced it. If model changed, document is **stale**.

#### Principle 2: Every value carries provenance

Documents must show where every number came from:

```
"Total area: 142 m²"           ← INSUFFICIENT
"Total area: 142 m² (sum of 6 rooms · auto-calculated)"  ← REQUIRED
```

Tables include status columns: `USR` (user-set), `DEF` (default), `CALC` (calculated), `ENG` (engineer).

#### Principle 3: Standards reference is mandatory

Every calculated value must reference its standard:

```
Wire size: 4 mm² (วสท. 2001-56 §5.5.2 Table 5-2 row "16A breaker")
```

If a value has no standard reference, it's a `default` and must be marked.

#### Principle 4: Audit chain is unbreakable

Every document carries the **audit tag**:

```
SCAFFOLD-RUN:proj-001:v3:run-009
       └ project   └ spec  └ run id
```

This tag links the document → the design run → the input model → the user actions. Engineer signoff signs *the tag*, not the PDF content.

#### Principle 5: Three audiences, three packages

Documents serve different readers:

```
Owner:       what was built, what it costs, what to expect
Engineer:    what was calculated, what assumptions, what to verify  
Contractor:  what to buy, what quantities, what specifications
```

Same model → 3 packages with overlapping but distinct content.

### 1.2 What SCAFFOLD Documents Are NOT

- ❌ Not chat outputs (no AI text in deliverables)
- ❌ Not stylized for marketing (engineering-grade typography only)
- ❌ Not hand-edited (read-only at delivery)
- ❌ Not stamped by SCAFFOLD (engineer stamps after review)
- ❌ Not legal advice (disclaimers everywhere)

### 1.3 Document Confidence Levels

Every document carries a `confidence` band:

| Band | Meaning | When generated |
|---|---|---|
| `preliminary` | LOD < 200 — design intent only | Brief mode finishes |
| `for_review` | LOD 200-300 — engineer should verify | Initial calculations done |
| `for_construction` | LOD 350-400 — engineer signed off | After signoff |
| `as_built` | LOD 500 — verified after construction | Site verification updates |

---

## 2. Catalog Overview

### 2.1 The 17 Documents

| # | Document | Format | Discipline | Audience | LOD min |
|---|---|---|---|---|---|
| A1 | Floor plans | PDF | Architecture | All | 200 |
| A2 | CAD drawings | DXF | Architecture | Engineer/Contractor | 200 |
| A3 | Door schedule | XLSX | Architecture | Engineer/Contractor | 200 |
| A4 | Window schedule | XLSX | Architecture | Engineer/Contractor | 200 |
| A5 | Architecture BOQ | XLSX | Architecture | Owner/Contractor | 200 |
| E1 | Single-line diagram | PDF | Electrical | Engineer/Contractor | 200 |
| E2 | Load schedule | XLSX | Electrical | Engineer/Contractor | 200 |
| E3 | Lighting RCP | PDF | Electrical | Contractor | 200 |
| E4 | Receptacle plan | PDF | Electrical | Contractor | 200 |
| E5 | AutoLISP plugin | LSP | Electrical | Engineer (CAD) | 200 |
| S1 | Pipe layout | PDF | Sanitary | Engineer/Contractor | 200 |
| S2 | Fixture schedule | XLSX | Sanitary | Engineer/Contractor | 200 |
| S3 | Pump & tank calc | PDF | Sanitary | Engineer | 200 |
| S4 | Sanitary BOQ | XLSX | Sanitary | Owner/Contractor | 200 |
| C1 | Structural calc | PDF | Civil | Engineer | 300 |
| C2 | Rebar schedule | XLSX | Civil | Engineer | 300 |
| C3 | Concrete BOQ | XLSX | Civil | Owner/Contractor | 300 |
| C4 | Load combinations | PDF | Civil | Engineer | 300 |

Plus **3 cross-discipline documents**:

| # | Document | Format | Audience |
|---|---|---|---|
| X1 | Project summary report | PDF | Owner |
| X2 | Validation report | PDF | All |
| X3 | Audit pack | ZIP | Engineer |

Plus **3 audience packages**:

| # | Package | Contains |
|---|---|---|
| P1 | Owner package | X1, A1, A5, E2-summary, S4, C3 |
| P2 | Engineer package | All discipline docs + X2, X3 |
| P3 | Contractor package | A1-A4, E3-E4, S1-S2, all BOQs, A2 (DXF) |

### 2.2 Audit Tag Format

Every output file has a tag printed in the footer:

```
SCAFFOLD-RUN:{project_id}:{spec_version}:run-{run_id}

Example:
SCAFFOLD-RUN:proj-2026-001:v3:run-0009
```

This tag is also embedded in:
- PDF metadata (Producer + Subject fields)
- XLSX cell `metadata!B1`
- DXF block attribute `SCAFFOLD_AUDIT_TAG`
- LSP file header comment

---

## 3. Common Patterns

These patterns appear in *every* document. Spec'd once here so individual docs don't repeat.

### 3.1 Document Header Block

Every PDF/XLSX starts with:

```
┌─────────────────────────────────────────────────────────────┐
│ [SCAFFOLD logo]                                              │
│                                                              │
│ Document title           Discipline · LOD                    │
│ Project: {project name}                                      │
│ Owner:   {owner name}                                        │
│ Engineer: {engineer name + license}  (or "PENDING REVIEW")  │
│                                                              │
│ Generated: {timestamp ISO 8601}                              │
│ Spec version: v{n}                                           │
│ Run: {run_id}                                                │
│ Tag: SCAFFOLD-RUN:proj:v:run                                 │
│                                                              │
│ Confidence: PRELIMINARY / FOR REVIEW / FOR CONSTRUCTION      │
└─────────────────────────────────────────────────────────────┘
```

### 3.2 Status Column Convention

Every property table includes a `status` column:

| Code | Meaning | Color (XLSX) | Symbol (PDF) |
|---|---|---|---|
| `USR` | User-confirmed | Green `#16A34A` | ✓ |
| `DEF` | System default | Yellow `#CA8A04` | ✦ |
| `CALC` | Auto-calculated | Blue `#2563EB` | fx |
| `ENG` | Engineer-set | Purple `#7C3AED` | 🔒 |
| `UNK` | Unknown/missing | Red `#DC2626` | ⚠ |

### 3.3 Discipline Filter Color

Discipline-specific docs use a 3px left accent stripe on every card/row group:

```
Architecture: #475569 (slate)
Electrical:   #F59E0B (amber)
Sanitary:     #0EA5E9 (sky)
Civil:        #EA580C (orange)
```

### 3.4 Page Footer (PDF only)

```
─────────────────────────────────────────────────────────────
Page {n} of {total}                                           
{Document title} · v{spec}                                    
SCAFFOLD-RUN:{tag}                                            
                                                              
DISCLAIMER: This document is generated from a BIM model.     
For construction use, must be reviewed and signed by a       
licensed Thai engineer (PE).                                  
─────────────────────────────────────────────────────────────
```

### 3.5 Sheet Footer (XLSX only)

In every XLSX, sheet `metadata` contains:

```
A1: Document title
A2: Project: {name}
A3: Spec version: v{n}
A4: Run ID: {run_id}
A5: Audit tag: SCAFFOLD-RUN:...
A6: Generated: {timestamp}
A7: Engineer: {name + license OR "PENDING"}
A8: Disclaimer (full text)
```

### 3.6 Default Layer/Color (DXF/CAD)

Standard layer naming for DXF outputs:

```
A-WALL          arch walls       white (1)
A-DOOR          arch doors       cyan (4)
A-WIND          arch windows     cyan (4)
A-FURN          furniture        gray (8)
A-ANNO          annotations      green (3)
A-DIMS          dimensions       red (1)

E-LITE-CIRC     lighting circuit yellow (2)
E-LITE-FIXT     lighting fixture yellow (2)
E-RCPT          receptacles      magenta (6)
E-SLD           single-line      green (3)

P-PIPE-WTR      water pipes      blue (5)
P-PIPE-WST      waste pipes      brown (33)
P-FIXT          fixtures         cyan (4)

S-COLN          columns          red (1)
S-BEAM          beams            red (1)
S-SLAB          slabs            gray (8)
S-FOND          foundations      red (1)

X-GRID          grid lines       gray (252)
X-NORTH         north arrow      white (7)
X-SCALE         scale bar        white (7)
X-TITLE         title block      white (7)
```

### 3.7 Naming Conventions for Output Files

```
{project_id}_{discipline}_{document_code}_v{spec}_r{run_id}.{ext}

Examples:
proj-2026-001_arch_floor-plans_v3_r0009.pdf
proj-2026-001_elec_load-schedule_v3_r0009.xlsx
proj-2026-001_arch_cad-drawings_v3_r0009.dxf
proj-2026-001_owner-package_v3_r0009.zip
```

---

## 4. Architecture Documents

### 4.1 A1 — Floor Plans (PDF)

**Purpose:** 2D plan view drawings for each floor, showing walls, doors, windows, room labels, and dimensions. The single most-referenced document throughout construction.

**Audience:** All (owner reads, engineer reviews, contractor builds from)

**Trigger:** Regenerate when any architecture object changes (wall, door, window, room, dimension)

**Model inputs:**
- `Building.floors[]` (each floor produces 1 sheet)
- `Wall[]` (with type_code, thickness, height)
- `Door[]` (with type_code, swing direction, hardware)
- `Window[]` (with type_code, sill height)
- `Room[]` (with name_th, name_en, area_sqm, ceiling_height)
- `Dimension[]` (annotation lines)
- `Stair[]` if present

**Calculations:**
- Room area: `formula.geom_room_area` (polygon area in m²)
- Wall length: vector magnitude
- Net area excluding circulation: `formula.arch_net_area`

**Structure:**

```
Sheet 1 (per floor):
┌─────────────────────────────────────────────────────┐
│ [Header block — section 3.1]                        │
├─────────────────────────────────────────────────────┤
│                                                     │
│         ┌────────────────────────────┐              │
│         │     Floor plan drawing     │              │
│         │     (Konva → SVG → PDF)    │              │
│         │                            │              │
│         │  Walls (A-WALL layer)     │              │
│         │  Doors (A-DOOR layer)     │              │
│         │  Windows (A-WIND layer)   │              │
│         │  Room labels with area    │              │
│         │  Dimension strings        │              │
│         │                            │              │
│         └────────────────────────────┘              │
│                                                     │
│  North arrow      Scale: 1:50      Grid 1m         │
│                                                     │
├─────────────────────────────────────────────────────┤
│ Room schedule (this floor)                          │
│ ┌────┬───────────────┬────────┬─────────┬────────┐│
│ │ #  │ Name          │ Area   │ Ceiling │ Status ││
│ ├────┼───────────────┼────────┼─────────┼────────┤│
│ │ 1  │ Living        │ 32.0m² │ 2.7m    │ USR    ││
│ │ 2  │ Kitchen       │ 15.2m² │ 2.7m    │ USR    ││
│ │... │ ...           │ ...    │ ...     │ ...    ││
│ └────┴───────────────┴────────┴─────────┴────────┘│
│                                                     │
│ General notes:                                      │
│ - Dimensions in millimeters (mm)                    │
│ - Areas in square meters (m²)                       │
│ - Wall thickness: external 200mm, internal 100mm   │
│ - Floor-to-floor height: 3000mm                     │
│                                                     │
├─────────────────────────────────────────────────────┤
│ [Footer block — section 3.4]                        │
└─────────────────────────────────────────────────────┘
```

**Drawing rendering rules:**
- Walls: filled rectangles with hatch pattern based on type
- Doors: arc + door leaf, with swing direction
- Windows: parallel lines with sill marker
- Room labels: centered, 12pt, with area in italic 10pt below
- Dimensions: arrow strings outside walls, 9pt
- Scale: typically 1:50 for residential floor plans
- North arrow: top-right, ~30mm

**Standards:**
- วสท. 1018-2557 (architectural drawing conventions)
- TIS 1166-2557 (residential building standards)
- Royal Decree 2522 (Building Act compliance) for room dimensions

**Output spec:**
- Format: PDF/A-2b
- Page size: A3 (420 × 297 mm)
- Resolution: 300 DPI for raster, vector preferred
- One sheet per floor + 1 cover sheet
- File size target: < 5 MB total

**Edge cases:**
- LOD < 200: render with watermark "PRELIMINARY — DESIGN INTENT ONLY"
- Missing wall thickness: render as default 100mm with dashed line + warning
- Stair geometry incomplete: render bounding box with "STAIR — DETAIL TBD"
- Floor with 0 rooms: render empty grid with "EMPTY FLOOR" notice

**Generator:** `backend/document_engine/architecture/floor_plans.py`

---

### 4.2 A2 — CAD Drawings (DXF)

**Purpose:** AutoCAD-compatible vector drawings, ready for engineer to open in AutoCAD/BricsCAD/ZWCAD and modify. Round-trip capable — engineer's edits sync back to model via XDATA.

**Audience:** Engineer (primary), Contractor (consumes)

**Trigger:** Regenerate when any geometry changes; preserved engineer XDATA on round-trip

**Model inputs:** Same as A1 (floor plans), plus:
- All disciplines if user opts for "combined DXF" (default: separate per discipline)

**Structure:**

The DXF contains:
1. **Layer table** (per section 3.6)
2. **Block definitions** for repeating elements (door types D1, D2; window types WD1, WD2; lighting fixtures L1, L2; etc.)
3. **Title block** (block reference at lower-right of paper space)
4. **Model space** with full drawings at 1:1 scale (millimeters)
5. **Paper space layouts** (one per sheet, scaled appropriately)
6. **XDATA on every object:**
   - `appid: "SCAFFOLD"`
   - `1000: object_id` (UUID linking back to model)
   - `1000: type_code`
   - `1000: spec_version`

**XDATA round-trip pattern:**

```
SCAFFOLD object → DXF entity with XDATA → engineer edits → save DXF
       ↑                                                           ↓
       └──── parse XDATA → match by object_id → diff → apply ────┘
```

If engineer adds new objects without XDATA, they're imported as `kind: "engineer_drawn"` and require user/engineer review before promotion to typed objects.

**Standards:**
- AutoCAD R2010 minimum (AC1024 binary)
- Optional: AutoCAD R2018 (AC1032) for newer features
- DXF version: ASCII (for round-trip), with optional binary fallback

**Output spec:**
- Default version: R2010
- Bundle includes: R2010 + R2018 + PDF preview
- File size target: < 10 MB per drawing
- Encoding: UTF-8 (DXF ≥ R2007)
- Units: millimeters
- Insertion units: 4 (mm)

**Edge cases:**
- Object has no DXF representation: skip (logged in audit)
- Custom block name conflict: append `_SCAFFOLD` suffix
- Engineer modified XDATA: warn on import, require resolution

**Generator:** `backend/cad_engine/dxf_writer.py` (uses `ezdxf` library)

**See also:** Full spec in CAD plugin handoff (`03_DXF_GENERATION_PIPELINE.md`)

---

### 4.3 A3 — Door Schedule (XLSX)

**Purpose:** Tabular list of all doors with type, dimensions, hardware, location, quantity. Used by contractor for ordering and by engineer for review.

**Audience:** Engineer (review), Contractor (order)

**Trigger:** Regenerate when any door object changes

**Model inputs:**
- `Door[]` (instances)
- `DoorType[]` (catalog reference)
- `Wall[]` (host wall for each door)
- `Room[]` (door belongs to which room)

**Structure:**

```
Sheet 1: "Schedule"
┌─────┬──────┬───────┬────────┬─────────┬────────┬─────────────┬──────┬─────────┬──────┬──────┐
│ #   │ Type │ Width │ Height │ Material│ Frame  │ Hardware    │ Hand │ Location│ Qty  │ Stat │
├─────┼──────┼───────┼────────┼─────────┼────────┼─────────────┼──────┼─────────┼──────┼──────┤
│ D-1 │ D1   │ 900   │ 2100   │ Solid   │ Steel  │ Lever+Lock  │ R    │ Master  │ 1    │ USR  │
│ D-2 │ D1   │ 900   │ 2100   │ Solid   │ Steel  │ Lever+Lock  │ L    │ Bath2   │ 1    │ USR  │
│ D-3 │ D2   │ 700   │ 2100   │ Hollow  │ Wood   │ Privacy     │ R    │ Bath1   │ 1    │ DEF  │
│ ... │ ...  │ ...   │ ...    │ ...     │ ...    │ ...         │ ...  │ ...     │ ...  │ ...  │
└─────┴──────┴───────┴────────┴─────────┴────────┴─────────────┴──────┴─────────┴──────┴──────┘

Sheet 2: "Type Catalog"
┌──────┬──────────────────┬────────┬────────┬──────────┬─────────────┐
│ Code │ Description      │ Width  │ Height │ Material │ Default Use │
├──────┼──────────────────┼────────┼────────┼──────────┼─────────────┤
│ D1   │ Main entry door  │ 900    │ 2100   │ Solid    │ Bedrooms    │
│ D2   │ Bathroom door    │ 700    │ 2100   │ Hollow   │ Bathrooms   │
│ D3   │ Kitchen door     │ 800    │ 2100   │ Hollow   │ Kitchen     │
└──────┴──────────────────┴────────┴────────┴──────────┴─────────────┘

Sheet 3: "Summary"
- Total doors: 12
- By type: D1×8, D2×4
- By material: Solid×8, Hollow×4
- Estimated hardware cost: ฿24,000

Sheet 4: "metadata"  (per section 3.5)
```

**Standards:**
- TIS 853 (door dimensions for residential)
- วสท. (door schedule format conventions)

**Output spec:**
- Format: XLSX (Office Open XML)
- Sheets: Schedule, Type Catalog, Summary, metadata
- File size: < 200 KB
- Cell formatting: status column color-coded (section 3.2)

**Edge cases:**
- 0 doors: render empty schedule with note "No doors specified"
- Missing hardware spec: leave blank with `DEF` status
- Custom door type: prefix code with `D-CUSTOM-{n}`

**Generator:** `backend/document_engine/architecture/door_schedule.py` (uses `openpyxl`)

---

### 4.4 A4 — Window Schedule (XLSX)

**Purpose:** Tabular list of all windows. Same pattern as door schedule.

**Audience:** Engineer (review), Contractor (order)

**Trigger:** Regenerate when any window object changes

**Model inputs:**
- `Window[]`, `WindowType[]`, `Wall[]`, `Room[]`

**Structure:**

```
Sheet 1: "Schedule"
┌─────┬──────┬───────┬────────┬───────┬─────────┬────────┬─────────┬──────┬──────┐
│ #   │ Type │ Width │ Height │ Sill  │ Glazing │ Frame  │ Location│ Qty  │ Stat │
├─────┼──────┼───────┼────────┼───────┼─────────┼────────┼─────────┼──────┼──────┤
│ W-1 │ WD1  │ 1500  │ 1200   │ 900   │ Single  │ Alum   │ Living  │ 2    │ USR  │
│ W-2 │ WD1  │ 1500  │ 1200   │ 900   │ Single  │ Alum   │ Master  │ 1    │ USR  │
│ W-3 │ WD2  │ 600   │ 600    │ 1500  │ Frosted │ Alum   │ Bath1   │ 2    │ DEF  │
│ ... │ ...  │ ...   │ ...    │ ...   │ ...     │ ...    │ ...     │ ...  │ ...  │
└─────┴──────┴───────┴────────┴───────┴─────────┴────────┴─────────┴──────┴──────┘

Sheet 2: "Type Catalog"
Sheet 3: "Daylight Compliance"
┌──────────┬─────────┬─────────┬────────┬────────┬─────────┐
│ Room     │ Floor   │ W/F %   │ Req %  │ Status │ Action  │
├──────────┼─────────┼─────────┼────────┼────────┼─────────┤
│ Living   │ 32 m²   │ 11.2%   │ 10%    │ ✓      │         │
│ Bedroom2 │ 12 m²   │ 7.5%    │ 10%    │ ✗      │ Enlarge │
└──────────┴─────────┴─────────┴────────┴────────┴─────────┘

Sheet 4: "Summary"
Sheet 5: "metadata"
```

**Calculations:**
- Window-to-floor ratio: `formula.arch_window_floor_ratio` (= window_area / floor_area)
- Daylight compliance: `formula.arch_daylight_check` (TIS-1330 requires ≥10% for habitable rooms)

**Standards:**
- TIS 1330-2546 (daylight in residential rooms)
- วสท. (window schedule conventions)

**Output spec:**
- Format: XLSX
- 5 sheets
- File size: < 200 KB

**Edge cases:**
- Daylight compliance fail: highlight row in red, suggest action in summary
- Skylight or roof window: separate type prefix `SKY-`
- Sliding door (over 1800mm wide): may classify as door, not window

**Generator:** `backend/document_engine/architecture/window_schedule.py`

---

### 4.5 A5 — Architecture BOQ (XLSX)

**Purpose:** Bill of Quantities for architectural items — concrete, walls, doors, windows, finishes, roofing. Used by contractor for pricing.

**Audience:** Owner (cost overview), Contractor (pricing)

**Trigger:** Regenerate when any quantity-affecting object changes; or when price book updates

**Model inputs:**
- All architectural objects (walls, doors, windows, roof, floor finishes)
- `PriceBook` (current Thai construction prices, region-specific)

**Calculations:**
- Wall area: `formula.boq_wall_area` (length × height − openings)
- Roof area: `formula.boq_roof_area` (3D projected)
- Floor finish area: `formula.boq_floor_area` per room
- Painting area: walls + ceiling

**Structure:**

```
Sheet 1: "Summary"
┌──────────────────┬───────────┬─────────────┐
│ Section          │ Quantity  │ Cost (THB)  │
├──────────────────┼───────────┼─────────────┤
│ Foundation       │ 38 m³     │ 285,000     │
│ Walls            │ 220 m²    │ 198,000     │
│ Doors            │ 12 ea     │ 96,000      │
│ Windows          │ 8 ea      │ 72,000      │
│ Roofing          │ 90 m²     │ 135,000     │
│ Floor finishes   │ 142 m²    │ 78,100      │
│ Wall painting    │ 380 m²    │ 26,600      │
├──────────────────┼───────────┼─────────────┤
│ TOTAL            │           │ 890,700     │
└──────────────────┴───────────┴─────────────┘

Sheet 2: "Detail Items"
┌────┬─────────────────────────┬──────┬───────┬──────────┬──────────┬─────┐
│ #  │ Item                    │ Qty  │ Unit  │ Unit ฿   │ Total ฿  │Stat │
├────┼─────────────────────────┼──────┼───────┼──────────┼──────────┼─────┤
│ 1  │ Concrete wall 200mm     │ 38.0 │ m³    │ 7,500    │ 285,000  │CALC │
│ 2  │ Brick wall 100mm        │ 220  │ m²    │ 900      │ 198,000  │CALC │
│ 3  │ Door D1 solid 900×2100  │ 8    │ ea    │ 8,000    │ 64,000   │USR  │
│ 4  │ Door D2 hollow 700×2100 │ 4    │ ea    │ 8,000    │ 32,000   │USR  │
│ 5  │ Window WD1 1500×1200    │ 6    │ ea    │ 9,000    │ 54,000   │USR  │
│... │ ...                     │ ...  │ ...   │ ...      │ ...      │ ... │
└────┴─────────────────────────┴──────┴───────┴──────────┴──────────┴─────┘

Sheet 3: "Quantity Trace"  (each row links to source objects)
Sheet 4: "Price Book Info" (date, region, source)
Sheet 5: "Exclusions"     (what's NOT in this BOQ)
Sheet 6: "metadata"
```

**Standards:**
- Thai Construction Industry Standards (TCS)
- Royal Institute of Thai Engineers (วสท.) cost estimation guidelines

**Output spec:**
- Format: XLSX with formulas (live editable)
- Cells: Formulas reference price book; recalc on update
- File size: < 300 KB
- Currency: THB only (Phase 1)

**Edge cases:**
- No price book for region: use Bangkok as fallback, log warning
- Extreme price (>2σ from mean): highlight row, prompt for review
- Zero-quantity item: omit from detail, note in exclusions

**Generator:** `backend/document_engine/architecture/boq.py`

---

## 5. Electrical Documents

### 5.1 E1 — Single-Line Diagram (PDF)

**Purpose:** Schematic representation of electrical distribution from utility entry to final circuits. The most important electrical document; engineer must sign off on this.

**Audience:** Engineer (review/sign), Contractor (install)

**Trigger:** Regenerate when load schedule changes, breaker sizing changes, or panel topology changes

**Model inputs:**
- `ElectricalService` (incoming voltage, phase, ground system)
- `MainBreaker` (size, type)
- `Panel[]` (main panel + sub-panels)
- `Circuit[]` (each circuit with breaker, wire size, load)
- `LoadGroup[]` (lighting, receptacle, dedicated equipment)

**Calculations:**
- Demand factor: `formula.elec_demand_factor` (วสท. table 4-3)
- Breaker sizing: `formula.elec_breaker_size` (per circuit load × 1.25)
- Wire ampacity: `formula.elec_wire_ampacity` (วสท. table 5-2)
- Voltage drop: `formula.elec_voltage_drop` (≤ 3% per circuit)
- Total demand: `formula.elec_total_demand` (sum × demand factors)

**Structure:**

```
Single A3 sheet:
┌─────────────────────────────────────────────────────────────┐
│ [Header block — section 3.1]                                │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Utility (PEA/MEA)                                          │
│      │  230V 1Φ 50Hz (or 400V 3Φ for >100A)                │
│      │  Service drop: 16mm² THW                             │
│      ▼                                                      │
│  ┌────────┐                                                 │
│  │  kWh   │  Meter                                          │
│  │  meter │  (PEA-supplied)                                 │
│  └────────┘                                                 │
│      │                                                      │
│      ▼                                                      │
│  ┌────────┐                                                 │
│  │  MCB   │  Main breaker: 63A                              │
│  │  63A   │  Type: ABB S-Type or equivalent                 │
│  └────────┘                                                 │
│      │                                                      │
│      ▼                                                      │
│  ┌─────────────────────────────────┐                        │
│  │ Main Distribution Panel (MDP)   │                        │
│  │ Mounting: surface, IP30          │                        │
│  │ Brand: ABB / Schneider / equiv. │                        │
│  └────┬────────────────────────────┘                        │
│       │                                                      │
│       ├─ Circuit 1 ── 16A MCB ── 2.5mm² ── Lighting F1     │
│       │                                                      │
│       ├─ Circuit 2 ── 16A MCB ── 2.5mm² ── Lighting F2     │
│       │                                                      │
│       ├─ Circuit 3 ── 20A RCBO── 4mm² ──── Receptacle F1   │
│       │   (30mA RCD)                                         │
│       │                                                      │
│       ├─ Circuit 4 ── 20A RCBO── 4mm² ──── Receptacle F2   │
│       │   (30mA RCD)                                         │
│       │                                                      │
│       ├─ Circuit 5 ── 32A MCB ── 6mm² ──── Air-Con F1 18k  │
│       │                                                      │
│       ├─ Circuit 6 ── 25A MCB ── 4mm² ──── Air-Con F2 12k  │
│       │                                                      │
│       ├─ Circuit 7 ── 20A MCB ── 4mm² ──── Air-Con F2 9k   │
│       │                                                      │
│       ├─ Circuit 8 ── 32A RCBO── 6mm² ──── Kitchen heavy   │
│       │   (30mA RCD)   (3kW induction + 1.5kW microwave)    │
│       │                                                      │
│       └─ Circuit 9 ── 20A RCBO── 4mm² ──── Water heaters   │
│           (30mA RCD)   (2× 3.5kW units)                     │
│                                                             │
│  GROUND ROD ════════════ TT system ═════════ ≤ 5Ω           │
│                                                             │
│ ── Notes ──                                                 │
│ 1. All wire size for THW PVC insulated copper conductor    │
│ 2. RCBO = MCB + RCD combined, ELCB ≥ 30mA                  │
│ 3. Maximum voltage drop: 3% per circuit                    │
│ 4. Per วสท. 2001-56                                        │
│                                                             │
│ ── Demand Calculation ──                                    │
│ Total connected load:    23.4 kW                            │
│ Demand factor:           0.65                               │
│ Maximum demand:          15.2 kW                            │
│ Maximum demand current:  66 A @ 230V (1Φ)                  │
│ Selected main breaker:   63A (with margin)                  │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│ [Footer block — section 3.4]                                │
│ Engineer review required ↓                                   │
│ ☐ I, ___________ (PE ____), have reviewed this SLD         │
│   and certify it complies with วสท. 2001-56.                │
│   Signature: ____________  Date: ____________               │
└─────────────────────────────────────────────────────────────┘
```

**Drawing rules:**
- Symbols per IEC 60617 / วสท. standard
- Line types:
  - Power: solid 0.5mm
  - Control: dashed 0.25mm
  - Ground: solid 0.35mm with hatching
- Text: 8pt minimum, JetBrains Mono for numerics
- Layout: vertical flow (utility top, circuits bottom)
- Color: black + grayscale only (PDF/A compatible)

**Standards:**
- วสท. 2001-56 (Thai Electrical Code, latest edition)
- IEC 60617 (graphical symbols)
- Building Code BE 2522 (residential safety)

**Output spec:**
- Format: PDF/A-2b
- Page size: A3 landscape (420 × 297 mm)
- Resolution: vector PDF
- File size: < 1 MB
- One sheet (no continuation)

**Edge cases:**
- 3-phase system: redraw with 3 phases, neutral, ground
- Solar PV present: add inverter + DC switch + bidirectional meter
- Electric vehicle charger: dedicated 32A circuit shown
- Generator backup: ATS (auto-transfer switch) with 2 sources
- More than 12 circuits: split to 2 panels (MDP + sub-panel)

**Generator:** `backend/document_engine/electrical/sld.py` (renders via matplotlib + custom symbol library)

---

### 5.2 E2 — Load Schedule (XLSX)

**Purpose:** Detailed breakdown of every electrical circuit — load, breaker, wire, voltage drop. Engineer's primary calculation document.

**Audience:** Engineer (calculate/verify), Contractor (install)

**Trigger:** Regenerate when any load changes

**Model inputs:**
- `Circuit[]` (each circuit)
- `Load[]` (each load assigned to a circuit)
- `Wire[]` (per circuit; can be calculated)
- `LoadGroup` (logical grouping)

**Calculations:** Same set as E1 (SLD).

**Structure:**

```
Sheet 1: "Load Schedule"  (the main table)
┌────┬───────────────────┬──────┬──────┬───────┬──────┬──────┬──────┬──────┬──────┬──────┐
│Cir │ Description       │ Volt │ Type │ Watts │ Amps │ Brkr │ Wire │ Run  │ V-drop│Stat │
├────┼───────────────────┼──────┼──────┼───────┼──────┼──────┼──────┼──────┼──────┼──────┤
│ 1  │ Lighting F1       │ 230  │ MCB  │ 600   │ 2.6  │ 16A  │ 2.5  │ 25m  │ 1.8% │USR  │
│ 2  │ Lighting F2       │ 230  │ MCB  │ 480   │ 2.1  │ 16A  │ 2.5  │ 30m  │ 1.7% │USR  │
│ 3  │ Receptacle F1     │ 230  │ RCBO │ 1840* │ 8.0  │ 20A  │ 4    │ 28m  │ 2.3% │CALC │
│ 4  │ Receptacle F2     │ 230  │ RCBO │ 1380* │ 6.0  │ 20A  │ 4    │ 35m  │ 2.5% │CALC │
│ 5  │ AC Living 18k BTU │ 230  │ MCB  │ 1980  │ 8.6  │ 32A  │ 6    │ 22m  │ 1.5% │USR  │
│ 6  │ AC Master 12k BTU │ 230  │ MCB  │ 1320  │ 5.7  │ 25A  │ 4    │ 18m  │ 1.4% │USR  │
│ 7  │ AC BR2 9k BTU     │ 230  │ MCB  │ 990   │ 4.3  │ 20A  │ 4    │ 24m  │ 1.5% │USR  │
│ 8  │ Kitchen Heavy     │ 230  │ RCBO │ 5600  │ 24.3 │ 32A  │ 6    │ 12m  │ 0.9% │USR  │
│ 9  │ Water heaters     │ 230  │ RCBO │ 7000  │ 30.4 │ 32A  │ 6    │ 30m  │ 2.6% │USR  │
├────┼───────────────────┼──────┼──────┼───────┼──────┼──────┼──────┼──────┼──────┼──────┤
│Total connected         │      │      │ 21,190│ 92.1 │      │      │      │      │     │
│× Demand factor 0.65    │      │      │       │ 59.9 │      │      │      │      │     │
│Selected main breaker   │      │      │       │ 63A  │      │      │      │      │     │
└────┴───────────────────┴──────┴──────┴───────┴──────┴──────┴──────┴──────┴──────┴──────┘
* = receptacle estimated load (180 VA per outlet)

Sheet 2: "Per-Room Load"
┌──────────┬──────────┬─────────┬─────────┬─────────┬──────────┐
│ Room     │ Floor    │ Lights  │ Outlets │ AC      │ Total    │
├──────────┼──────────┼─────────┼─────────┼─────────┼──────────┤
│ Living   │ 1F       │ 4 ×15W  │ 6×180VA │ 18k BTU │ 3,140 W  │
│ Kitchen  │ 1F       │ 4 ×15W  │ 8×180VA │ —       │ 7,100 W  │
│ ...      │ ...      │ ...     │ ...     │ ...     │ ...      │
└──────────┴──────────┴─────────┴─────────┴─────────┴──────────┘

Sheet 3: "Demand Calculation"
┌──────────────────────────────┬──────────┬──────────┬──────────┐
│ Load Category                │ Connected│ DF       │ Demand   │
├──────────────────────────────┼──────────┼──────────┼──────────┤
│ Lighting                     │ 1,080 W  │ 1.00     │ 1,080 W  │
│ Receptacles (general)        │ 3,220 W  │ 0.50     │ 1,610 W  │
│ AC                           │ 4,290 W  │ 1.00     │ 4,290 W  │
│ Kitchen                      │ 5,600 W  │ 0.65     │ 3,640 W  │
│ Water heaters                │ 7,000 W  │ 0.65     │ 4,550 W  │
├──────────────────────────────┼──────────┼──────────┼──────────┤
│ TOTAL                        │ 21,190 W │          │ 15,170 W │
│ at 230V 1Φ                   │          │          │ 65.9 A   │
│ Selected main breaker        │          │          │ 63 A     │
└──────────────────────────────┴──────────┴──────────┴──────────┘

Sheet 4: "Voltage Drop Detail"
For each circuit:
  V-drop% = (2 × R × I × L) / V × 100
  where R = wire resistance (Ω/km from วสท. table 5-2)
        I = circuit current
        L = run length (m)

Sheet 5: "Standard Compliance"
- ☑ All RCD circuits ≤ 30 mA (วสท. 4.5.3)
- ☑ Kitchen heavy load on dedicated circuit (วสท. 4.6)
- ☑ Voltage drop ≤ 3% (วสท. 5.5.1)
- ☑ All ground rods ≤ 5Ω (วสท. 6.2.1)
- ☑ Demand factor applied per Table 4-3
- ⚠ Solar PV not yet specified (LOD 200 limit)

Sheet 6: "metadata"
```

**Standards:**
- วสท. 2001-56 sections 4 (loads), 5 (wiring), 6 (grounding)
- TIS 11-2553 (PVC wire)
- IEC 60898 (MCB), IEC 61008 (RCD)

**Output spec:**
- Format: XLSX with live formulas
- 6 sheets
- Status column color-coded
- File size: < 250 KB

**Edge cases:**
- Voltage drop > 3%: highlight cell red, suggest larger wire size
- 3-phase load: split row into 3 phases (L1/L2/L3)
- Demand factor not specified: use 1.00 (most conservative), warn user
- Specialty load (welder, pool pump): mark `SPECIAL` and require engineer

**Generator:** `backend/document_engine/electrical/load_schedule.py`

---

### 5.3 E3 — Lighting RCP (PDF)

**Purpose:** Reflected Ceiling Plan — top-down view showing lighting fixture positions, types, switch locations, switch-to-fixture wiring.

**Audience:** Contractor (install per location), Engineer (review)

**Trigger:** Regenerate when fixtures or switches change

**Model inputs:**
- `LightingFixture[]` (position, type, mounting)
- `Switch[]` (position, type, wiring group)
- `LightingCircuit[]`
- `Room[]`
- `Wall[]`

**Calculations:**
- Lux level per room: `formula.elec_lux_per_room` (lumens × utilization / area)
- Fixture spacing: `formula.elec_fixture_spacing` (max 1.5× ceiling height)

**Structure:**

```
One sheet per floor (typically 2-3 sheets):
┌─────────────────────────────────────────────────────────────┐
│ [Header block]                                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│         Floor 1 — Lighting RCP                              │
│                                                             │
│  ┌──────────────────────────────────────────────┐           │
│  │  ◯ L1     ◯ L1     ◯ L1                     │           │
│  │                                                │          │
│  │              ◯ L1         Living            │          │
│  │                                                │          │
│  │  ╳ S-1     ◯ L1                              │           │
│  │                                                │          │
│  │  ──────────────────────────                   │           │
│  │  ◯ L2  ◯ L2  ◯ L2  ◯ L2                     │           │
│  │  ◯ L2  ◯ L2  ◯ L2  ◯ L2                     │           │
│  │              Kitchen                            │          │
│  │                                                │          │
│  │  ╳ S-2,3  (3-way switch)                    │           │
│  └──────────────────────────────────────────────┘           │
│                                                             │
│ ── Symbol legend ──                                         │
│ ◯ L1 = Recessed downlight 15W LED 3000K, 100mm             │
│ ◯ L2 = Recessed downlight 12W LED 4000K, 80mm              │
│ ◯ L3 = Pendant LED 30W warm white                            │
│ ╳ S-n = Single-pole switch, n = circuit ID                  │
│ ╳ S-n,m = Multi-way switch                                  │
│                                                             │
│ ── Fixture schedule (this floor) ──                         │
│ ┌──────┬──────┬──────┬──────────────┬───────┐              │
│ │ Tag  │ Qty  │ Watt │ Type         │ Lumen │              │
│ ├──────┼──────┼──────┼──────────────┼───────┤              │
│ │ L1   │ 5    │ 15   │ Downlight    │ 1,200 │              │
│ │ L2   │ 8    │ 12   │ Downlight    │ 950   │              │
│ │ L3   │ 1    │ 30   │ Pendant      │ 2,800 │              │
│ └──────┴──────┴──────┴──────────────┴───────┘              │
│                                                             │
│ ── Lux compliance ──                                        │
│ Living: 287 lux (target 200-300 for general)  ✓             │
│ Kitchen: 542 lux (target 500-750 for task)    ✓             │
│ ...                                                          │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│ [Footer]                                                     │
└─────────────────────────────────────────────────────────────┘
```

**Standards:**
- TIS 1995-2546 (illumination levels)
- วสท. (lighting design conventions)
- DIALux (industry calculation reference)

**Output spec:**
- Format: PDF/A-2b
- Page size: A3 landscape
- Sheets: one per floor + cover
- Resolution: vector PDF
- File size: < 3 MB total

**Edge cases:**
- Lux level fail: highlight room red, list shortfall in compliance table
- Architectural feature (skylight) affecting natural light: note with daylight contribution
- Decorative lighting (no functional lux): exclude from compliance check

**Generator:** `backend/document_engine/electrical/lighting_rcp.py`

---

### 5.4 E4 — Receptacle Plan (PDF)

**Purpose:** Top-down view showing every electrical outlet, its mounting height, dedicated/shared circuit assignment.

**Audience:** Contractor (install)

**Trigger:** Regenerate when outlets change

**Model inputs:**
- `Receptacle[]` (position, type, height, circuit)
- `Wall[]`
- `Room[]`

**Structure:** Similar to E3 but showing outlets instead of fixtures.

**Specific elements:**
- Symbol per outlet:
  - `▪` Standard 16A outlet
  - `▪+` 16A with USB
  - `▪̂` Outdoor weather-protected
  - `▪G` GFCI / RCD-protected (kitchen, bath)
  - `▪D` Dedicated (AC, kitchen heavy)
- Mounting height annotated: standard 300mm AFF, kitchen 1100mm AFF, bath 1100mm + 300mm offset from water source
- Outlet spacing: per วสท. — every 12 ft (3.6m) on convenience walls

**Standards:**
- วสท. 2001-56 §4 (receptacle requirements)
- IEC 60884 (outlet types)

**Output spec:** Same as E3.

**Edge cases:**
- Outlet within 1m of water source: must be GFCI/RCD
- Outdoor outlet: weather-protected enclosure required
- Outlet behind furniture/fixed object: warn in audit

**Generator:** `backend/document_engine/electrical/receptacle_plan.py`

---

### 5.5 E5 — AutoLISP Plugin (LSP)

**Purpose:** AutoCAD-native script that engineer can load (`appload` command) into AutoCAD to insert SCAFFOLD blocks/circuits at correct positions.

**Audience:** Engineer (CAD power user)

**Trigger:** Regenerate when DXF regenerates

**Format:** Plain text (`.lsp`) — Visual LISP / AutoLISP

**Structure:**

```lisp
;; SCAFFOLD AutoLISP Plugin
;; Project: บ้านนายท่าน
;; Run: SCAFFOLD-RUN:proj-2026-001:v3:r-0009
;; Generated: 2026-05-12T14:30:00+07:00
;; Source: SCAFFOLD BIM model
;; Insert command: (s_load)
;; Standard: วสท. 2001-56

(defun c:s_load (/ ...)
  (princ "\nSCAFFOLD plugin loaded.")
  (princ "\nCommands available:")
  (princ "\n  S_INSERT_LIGHTING — insert all lighting fixtures")
  (princ "\n  S_INSERT_RECEPTACLES — insert all outlets")
  (princ "\n  S_INSERT_PANEL — insert main panel block")
  (princ "\n  S_INSERT_CIRCUITS — draw all circuit lines")
  (princ "\n  S_INSERT_ALL — insert everything")
  (princ "\n")
  (princ)
)

(defun c:s_insert_lighting (/ pt)
  ;; Insert each lighting fixture with type and circuit info
  (command "_insert" "L1_block" '(2400 1200 0) 1 1 0)
  (command "_insert" "L1_block" '(4800 1200 0) 1 1 0)
  ;; ...
  (princ "\nInserted 13 lighting fixtures.")
  (princ)
)

(defun c:s_insert_receptacles (/ ...)
  ;; ...similar pattern
)

;; Block definitions (or imported)
(defun s_define_blocks (/ ...)
  ;; L1 block — recessed downlight
  ;; L2 block — pendant
  ;; etc.
)

;; Auto-run
(s_load)
(princ)
```

**Embedded data:** All positions, types, circuit IDs encoded as LISP literals.

**Standards:** Visual LISP / AutoLISP (AutoCAD R2010+)

**Output spec:**
- Encoding: UTF-8 with BOM
- Line ending: CRLF (Windows)
- File size: typically 50-200 KB
- Comments in Thai allowed (UTF-8 supports)

**Edge cases:**
- Block library not loaded: warn user, offer to import standard SCAFFOLD blocks
- AutoCAD version too old: detect via API, warn
- Script runs into errors: log to AutoCAD command line, continue

**Generator:** `backend/cad_engine/lisp_writer.py`

---

## 6. Sanitary Documents

### 6.1 S1 — Pipe Layout (PDF)

**Purpose:** Top-down view of water supply and waste pipe routing per floor.

**Audience:** Engineer (review), Contractor (install)

**Trigger:** Regenerate when pipes/fixtures change

**Model inputs:**
- `Pipe[]` (water supply + waste)
- `Fixture[]` (toilet, shower, sink, etc.)
- `Riser` (vertical chase locations)
- `MainShutoff`, `WaterMeter`

**Calculations:**
- Pipe sizing: `formula.sani_pipe_size` (per WSFU per UPC table)
- Slope: `formula.sani_slope` (waste min 1:50)
- Vent: `formula.sani_vent_size` (waste pipe diameter rules)

**Structure:** Per floor:
- Top-down plan with pipes annotated
- Water supply: blue lines
- Waste: brown lines
- Vent: dashed lines
- Fixture symbols
- Riser locations marked
- Main shutoff valve
- Water meter location

**Standards:**
- UPC (Uniform Plumbing Code) 2018 — informally followed
- วสท. (Thai)
- TIS 22-2516 (pipe sizing)

**Output spec:** Similar to A1 — A3 sheets per floor.

**Edge cases:** Pump-required (low pressure / high-rise basement), septic system layout, grey-water reuse system.

**Generator:** `backend/document_engine/sanitary/pipe_layout.py`

---

### 6.2 S2 — Fixture Schedule (XLSX)

**Purpose:** Tabular list of plumbing fixtures with WSFU (Water Supply Fixture Units), water demand, mounting type.

**Audience:** Engineer, Contractor

**Trigger:** Regenerate when fixtures change

**Model inputs:** `Fixture[]`, `FixtureType[]`

**Structure:**

```
Sheet 1: "Schedule"
┌─────┬──────┬─────────────────┬──────┬────────┬──────────┬────────┐
│ #   │ Type │ Description     │ WSFU │ Watts  │ Location │ Status │
├─────┼──────┼─────────────────┼──────┼────────┼──────────┼────────┤
│ F-1 │ WC1  │ Toilet 4.5L     │ 2.5  │ —      │ Bath1    │ USR    │
│ F-2 │ WC1  │ Toilet 4.5L     │ 2.5  │ —      │ Bath2    │ USR    │
│ F-3 │ SH1  │ Shower mixer    │ 2.0  │ —      │ Bath1    │ USR    │
│ F-4 │ WH1  │ Water heater 3.5kW│ —  │ 3,500  │ Bath1    │ USR    │
│ F-5 │ SK1  │ Kitchen sink dbl│ 1.5  │ —      │ Kitchen  │ USR    │
│ F-6 │ WB1  │ Bathroom basin  │ 1.0  │ —      │ Bath1    │ USR    │
│ ... │ ...  │ ...             │ ...  │ ...    │ ...      │ ...    │
├─────┼──────┼─────────────────┼──────┼────────┼──────────┼────────┤
│Total                          │ 28   │ 7,000  │          │        │
└─────┴──────┴─────────────────┴──────┴────────┴──────────┴────────┘

Sheet 2: "Demand Calc"
WSFU: 28 → demand 28 GPM (UPC table)
       → 1.77 m³/hr peak supply
       → tank size: 0.5 × peak/hr = 0.9 m³ minimum

Sheet 3: "Type Catalog"
Sheet 4: "metadata"
```

**Standards:** UPC, วสท., TIS

**Output spec:** XLSX 4 sheets, < 200 KB

**Edge cases:** Multiple bath fixtures sharing valve, tankless heater (no demand), greywater reuse.

**Generator:** `backend/document_engine/sanitary/fixture_schedule.py`

---

### 6.3 S3 — Pump & Tank Calculation (PDF)

**Purpose:** Engineer document for sizing water pump, water tank, and septic tank.

**Audience:** Engineer

**Trigger:** Regenerate when total fixture count or building size changes

**Model inputs:** `FixtureSchedule`, `Building.occupants`, `Site.elevation`

**Calculations:**
- Daily water demand: `formula.sani_daily_demand` (occupants × 200 L/day per วสท.)
- Peak factor: `formula.sani_peak_factor` (3-hour peak)
- Pump head: `formula.sani_pump_head` (static + friction + residual)
- Tank size: `formula.sani_tank_size` (1-day storage minimum)
- Septic tank: `formula.sani_septic_size` (วสท. + Royal Decree)

**Structure:**

```
Single sheet:
┌─────────────────────────────────────────────────────────────┐
│ [Header]                                                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ ── Input Summary ──                                         │
│ Building floor area:    142 m²                              │
│ Occupants (estimated):   4                                  │
│ Total fixtures:         14 (WSFU 28)                        │
│ Site elevation:         12 m above MSL                      │
│ Source water pressure:  3 bar (PEA standard)                │
│                                                             │
│ ── Daily Water Demand ──                                    │
│ Per occupant:           200 L/day (วสท. residential)        │
│ Total daily:            800 L/day                           │
│ With 10% margin:        880 L/day                           │
│                                                             │
│ ── Peak Demand ──                                           │
│ WSFU 28 → GPM 28 (UPC table A-1)                            │
│ → 1.77 m³/hr                                                 │
│                                                             │
│ ── Tank Sizing ──                                           │
│ Storage requirement:    1 × daily = 880 L                   │
│ Selected tank:          1,000 L PE tank, surface mount      │
│ Backup duration:        24 hours                            │
│                                                             │
│ ── Pump Head Calculation ──                                 │
│ Static head:            6 m (tank to highest fixture)       │
│ Friction loss:          1.5 m (pipe length × factor)        │
│ Residual head:          7 m (per fixture standard)          │
│ Total head:             14.5 m                              │
│ Selected pump:          Grundfos CM3-3 or equivalent        │
│                          Q max: 3 m³/hr · H max: 25 m       │
│                                                             │
│ ── Septic Tank ──                                           │
│ Per occupant:           150 L                               │
│ Total:                  600 L                               │
│ Required size:          1,200 L (with 100% safety)          │
│ Selected:               1,500 L precast concrete            │
│                                                             │
│ ── Engineering Notes ──                                     │
│ - Pump should run on level switch (auto)                   │
│ - Tank elevation must allow gravity flow to all fixtures   │
│ - Septic tank must be ≥ 5m from property line              │
│ - Per Royal Decree BE 2522 §63                              │
│                                                             │
│ ── Engineer Signoff ──                                      │
│ ☐ I certify the above calculations comply with applicable │
│   Thai standards.                                            │
│ Signature: _____________ License: _________ Date: ________  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**Standards:**
- UPC 2018
- วสท. (water supply)
- Royal Decree BE 2522 (septic tank locations)
- TIS 1379-2545 (PE tanks)

**Output spec:** PDF A3 single sheet, < 500 KB

**Edge cases:** Booster pump for high floor, dual tank with crossover, soak-away vs septic in rural area.

**Generator:** `backend/document_engine/sanitary/pump_tank_calc.py`

---

### 6.4 S4 — Sanitary BOQ (XLSX)

**Purpose:** Bill of Quantities for sanitary items.

**Audience:** Owner, Contractor

**Trigger:** Same as A5

**Model inputs:** All plumbing objects, current PriceBook

**Structure:** Same pattern as A5, with sections:
- Pipes (water, waste, vent — separate by material/diameter)
- Fittings (elbows, tees, valves)
- Fixtures (toilets, sinks, showers, water heaters)
- Pump and tank
- Septic tank
- Labor

**Calculations:** Pipe length per pipe size, fitting count per junction, fixture quantity.

**Standards:** Same as S2

**Output spec:** XLSX 6 sheets, < 250 KB

**Generator:** `backend/document_engine/sanitary/boq.py`

---

## 7. Civil/Structural Documents

### 7.1 C1 — Structural Calculation (PDF)

**Purpose:** Engineer-grade structural design report for beams, columns, footings.

**Audience:** Engineer (write/review/sign)

**Trigger:** Regenerate when structural objects change OR loads change

**Model inputs:**
- `Beam[]`, `Column[]`, `Footing[]`, `Slab[]`
- `Load[]` (dead, live, wind, seismic)
- `LoadCombination[]`
- `SiteCondition` (soil, seismic zone)

**Calculations:**
- Beam shear: `formula.civ_beam_shear`
- Beam moment: `formula.civ_beam_moment`
- Beam reinforcement: `formula.civ_beam_rebar`
- Column axial: `formula.civ_column_axial`
- Column reinforcement: `formula.civ_column_rebar`
- Footing bearing: `formula.civ_footing_bearing`

**Structure:**

```
Multiple sheets (A4 portrait):

Sheet 1: Cover & Summary
Sheet 2: Design Criteria
  - Codes: ACI 318-19, วสท. 1018-2557, TIS 24-2548
  - Concrete: f'c = 240 ksc (24 MPa)
  - Steel: fy = 4000 ksc (392 MPa)
  - Soil bearing: 8 t/m² (assumed; verify on site)
  - Seismic: Zone 1 (Bangkok), Sa = 0.2g
  
Sheet 3: Load Definition
  - Dead load: per material × volume (calculated)
  - Live load: residential 200 kg/m² (TIS)
  - Wind: 80 km/hr (Bangkok per ASCE 7-22)
  - Seismic: per zone

Sheet 4-N: Per-Element Calculation
  Beam B1:
    Span: 4.0 m
    Width × Depth: 200 × 400 mm
    Loads: DL 1.5 kN/m + LL 2.0 kN/m
    Combination 1.4D + 1.7L: 5.5 kN/m
    Max moment: M = 11 kN-m
    Required As: 270 mm² → 2 × DB12 = 226 mm² → upsize to 2 × DB16
    Provided: 402 mm² ✓
    Stirrups: DB6 @ 150mm (both ends) / @ 200mm (middle)
    
  Column C1:
    Cross section: 200 × 200 mm
    Axial: 25 kN
    Required steel: 4% × 40,000 = 1,600 mm² → 4 × DB16 = 800 mm²
    Underdesigned — upsize to 4 × DB20 = 1,256 mm² ✓
    Ties: DB6 @ 150mm
  
  ... (continue for all elements)

Sheet N+1: Foundation
  Footing F1 (under C1):
    Plan size: 1.0 × 1.0 m
    Depth: 0.5 m
    Bearing pressure: 25 kN / 1 m² = 2.5 t/m²  (≤ 8 t/m² ✓)
    Reinforcement: DB12 @ 200mm bothways
    Concrete cover: 50mm bottom, 50mm sides

Final Sheet: Engineer Signoff
  ☐ I certify these structural calculations comply with
    ACI 318-19 / วสท. / TIS / Royal Decree.
  Signature: __________ License: ________ Date: ________
```

**Standards:**
- ACI 318-19 (concrete design)
- วสท. 1018-2557 (Thai building code)
- TIS 24-2548 (deformed bars)
- TIS 20-2543 (round bars)
- Royal Decree BE 2522 (residential building act)
- ASCE 7-22 (loads, where adopted)

**Output spec:** PDF A4 portrait, multiple sheets, < 5 MB

**Edge cases:**
- LOD < 300: render as preliminary with all assumptions disclosed
- Site soil unknown: use 8 t/m² assumption, mark for verification
- Earthquake zone variation: use most conservative assumption
- Beam over door: detail as deep beam vs straight slab transfer
- Special conditions (cantilevers, transfer slabs): require engineer custom calc

**Generator:** `backend/document_engine/civil/structural_calc.py`

---

### 7.2 C2 — Rebar Schedule (XLSX)

**Purpose:** Detailed bar schedule listing every reinforcing bar with size, length, bend type, weight.

**Audience:** Engineer (review), Contractor (cut/bend/place)

**Trigger:** Regenerate when structural design changes

**Model inputs:** `Rebar[]` (each bar of every element)

**Structure:**

```
Sheet 1: "Bar Schedule"
┌────┬────┬─────┬───────┬──────┬─────────┬──────┬───────┬───────┬──────┐
│ Mk │ Pos│Size │Length │ Qty  │ Bend    │ Hook │Weight │Element│Stat  │
├────┼────┼─────┼───────┼──────┼─────────┼──────┼───────┼───────┼──────┤
│ B1a│ Top│DB16 │ 4200  │ 2    │ S       │ —    │ 13.4kg│B1     │CALC  │
│ B1b│ Bot│DB16 │ 4200  │ 2    │ S       │ —    │ 13.4kg│B1     │CALC  │
│ B1c│ Stp│DB6  │ 1800  │ 24   │ U       │ 90°  │ 26.0kg│B1     │CALC  │
│ ...│... │ ... │ ...   │ ...  │ ...     │ ...  │...    │...    │ ...  │
├────┼────┼─────┼───────┼──────┼─────────┼──────┼───────┼───────┼──────┤
│Total                          │      │         │      │ 4,820k│       │
└────┴────┴─────┴───────┴──────┴─────────┴──────┴───────┴───────┴──────┘

Sheet 2: "Bend Diagrams"
For each bend type (U, S, Z, etc.) — drawing with dimensions

Sheet 3: "Bar Tally"
By size (DB6, DB10, DB12, DB16, DB20, DB25):
  Total length (m), total weight (kg), waste %, total cost (THB)

Sheet 4: "Element Summary"
Per beam/column/footing: total rebar weight, density (kg/m³)

Sheet 5: "metadata"
```

**Standards:**
- ACI 315-99 (reinforcing detail manual)
- วสท. (Thai construction standard)
- TIS 24, TIS 20

**Output spec:** XLSX 5 sheets, < 300 KB

**Edge cases:** Splices > 30 dia, hooked bars in beam-column joint, top vs bottom bar continuity.

**Generator:** `backend/document_engine/civil/rebar_schedule.py`

---

### 7.3 C3 — Concrete BOQ (XLSX)

**Purpose:** Bill of Quantities for civil/structural items.

**Audience:** Owner, Contractor

**Trigger:** Same as A5

**Structure:** Same pattern, with sections:
- Concrete (by grade — f'c = 240 ksc, 280 ksc, etc.)
- Reinforcing bars (by size and total weight)
- Formwork (by m²)
- Site preparation (excavation, backfill)
- Labor

**Calculations:** Volume of concrete per element, weight of rebar from C2.

**Output spec:** XLSX, < 250 KB

**Generator:** `backend/document_engine/civil/boq.py`

---

### 7.4 C4 — Load Combinations (PDF)

**Purpose:** Engineer reference document showing all load combinations used in structural analysis.

**Audience:** Engineer (review/verify)

**Trigger:** Regenerate when load model changes

**Model inputs:** `Load[]`, `LoadCombination[]`, `SiteCondition`

**Structure:** Single sheet showing:
- Each combination formula (e.g., 1.4D + 1.7L per ACI)
- Numerical values for each load type
- Reference to elements where each combination governs
- Worst-case combination identified

**Standards:** ASCE 7-22, ACI 318-19, วสท.

**Output spec:** PDF A4, single sheet, < 200 KB

**Generator:** `backend/document_engine/civil/load_combinations.py`

---

## 8. Cross-Discipline Documents

### 8.1 X1 — Project Summary Report (PDF)

**Purpose:** High-level overview for owner — what was designed, what it costs, what to expect.

**Audience:** Owner (primary), prospective contractors (overview)

**Trigger:** Generated on milestone (LOD 200, 300, 400) or on-demand

**Model inputs:** Aggregated from all model + all calculations + all BOQ

**Structure:**

```
Cover Sheet:
┌─────────────────────────────────────────────────────────────┐
│              SCAFFOLD                                        │
│              Project Summary Report                          │
│                                                             │
│              [Visual: 3D rendering of building]              │
│                                                             │
│              Project: บ้านนายท่าน                            │
│              Location: กรุงเทพมหานคร                          │
│              Spec: v3 · LOD 200 · For Review                │
│              Generated: 12 May 2026                          │
└─────────────────────────────────────────────────────────────┘

Section 1: Project Overview
  - Address, lot size, building footprint
  - Number of floors, total area, total volume
  - Occupants design count

Section 2: Owner's Brief Summary  
  - The original Thai sentence input
  - System interpretation

Section 3: Design Decisions (System-Made)
  - 47 default values applied
  - List of major decisions: wall thickness, ceiling height, etc.

Section 4: Room Summary
  Per floor:
  - Each room: name, area, ceiling height, occupancy
  
Section 5: System Summary
  - Electrical: total demand, panel size, circuits count
  - Plumbing: water tank, septic, fixtures count
  - Structure: foundation type, primary structural system
  
Section 6: Budget Summary
  ┌──────────────────────┬──────────────┬─────────┐
  │ Discipline           │ Cost (THB)   │ % Total │
  ├──────────────────────┼──────────────┼─────────┤
  │ Architecture         │ 890,700      │ 36%     │
  │ Electrical           │ 320,000      │ 13%     │
  │ Sanitary             │ 180,000      │ 7%      │
  │ Structural           │ 1,070,000    │ 44%     │
  ├──────────────────────┼──────────────┼─────────┤
  │ TOTAL                │ 2,460,700    │ 100%    │
  │ +Labor (~25%)        │ 615,175      │         │
  │ TOTAL with labor     │ 3,075,875    │         │
  └──────────────────────┴──────────────┴─────────┘
  
  Confidence: ±15% (preliminary; subject to engineer review)

Section 7: Major Warnings
  - Items requiring attention before proceeding
  - Highlighted issues from validation

Section 8: Visual Preview
  - Floor plan thumbnails
  - 3D rendering snapshots
  - Key elevation drawings

Section 9: Next Steps Recommended
  - Engineer review (estimated 30 min)
  - Site survey (recommended)
  - Permitting timeline
  
Section 10: Disclaimer
  This report is generated from a BIM model. Final design
  requires Thai-licensed engineer signoff. Numbers shown are
  estimates and subject to ±15% margin.

[Footer with audit tag]
```

**Standards:** No specific standard — follows Thai industry conventions for owner reports

**Output spec:** PDF/A-2b, A4 portrait, ~10-15 sheets, < 8 MB

**Edge cases:** LOD < 200 cannot generate this report; show pre-summary stub instead.

**Generator:** `backend/document_engine/cross/summary_report.py`

---

### 8.2 X2 — Validation Report (PDF)

**Purpose:** Compliance check against all applicable standards.

**Audience:** All

**Trigger:** Manual (by user) or auto-run on every save

**Model inputs:** Entire model + ValidationRules table

**Structure:**

```
Cover

Section 1: Summary by Severity
  Critical: 1 issue
  Warning: 2 issues
  Info: 3 issues
  Passed: 47 checks

Section 2: Critical Issues
  Per issue:
  - Severity: CRITICAL
  - Discipline: ARCH
  - Rule: TIS-1330 §5.3.2
  - Location: Floor 1 · Bedroom 2
  - Cause: Window/floor ratio is 8% (< 10% required)
  - Suggestion: Enlarge window WD2 by 200mm
  - Reference: link to standard
  - Linked object: Window WD2 (id: window-uuid)

Section 3: Warnings
Section 4: Informational Notes
Section 5: Passed Checks (full list)
Section 6: Skipped Checks (rules not applicable)
Section 7: Rule Reference Index
Section 8: Source Object Reference

[Footer]
```

**Standards:** All applicable standards from rule set

**Output spec:** PDF A4 portrait, ~5-15 sheets

**Generator:** `backend/document_engine/cross/validation_report.py`

---

### 8.3 X3 — Audit Pack (ZIP)

**Purpose:** Complete record of project for legal/regulatory archive.

**Audience:** Engineer, regulatory authority, legal counsel

**Trigger:** Generated at engineer signoff

**Contents:**

```
X3_audit_pack_{run_id}.zip
├── manifest.json                  # Full run metadata
├── inputs/
│   ├── user_brief.txt             # Original Thai sentence
│   ├── conversation_log.txt       # Full chat history (Brief mode)
│   └── form_inputs.json           # If structured input used
├── snapshots/
│   ├── model_initial.json         # Model at LOD 100
│   ├── model_design.json          # Model at LOD 200
│   └── model_final.json           # Model at LOD signed
├── design_runs/
│   ├── run_0001_initial.json
│   ├── run_0002_revision.json
│   └── ...
├── calculations/
│   ├── electrical_calc.json       # Full calc trace
│   ├── sanitary_calc.json
│   ├── structural_calc.json
│   └── formula_audit.json         # Which formula used where
├── documents/                     # Final delivered docs
│   ├── floor_plans.pdf
│   ├── sld.pdf
│   └── ... (all 17)
├── standards/
│   ├── standards_used.json        # Every standard cited
│   ├── code_versions.json         # Code version dates
│   └── deviations.json            # Where defaults overrode
├── audit_trail/
│   ├── user_actions.csv           # Every user action
│   ├── ai_decisions.csv           # Every AI inference
│   └── system_events.csv          # System-generated events
├── signatures/
│   ├── engineer_signoff.pdf       # Signed PDF
│   └── signoff_metadata.json
└── README.md                      # Reading guide
```

**Standards:**
- Conforms to Thai engineering record-keeping requirements
- Internally consistent: every cited reference resolvable

**Output spec:** ZIP, ~50-200 MB depending on document size

**Generator:** `backend/document_engine/cross/audit_pack.py`

---

## 9. Project Packages

### 9.1 P1 — Owner Package (ZIP)

**Contains:** Documents the owner needs to review/approve, see budget, and present to family/spouse.

```
P1_owner_package_{run_id}.zip
├── 01_Project_Summary.pdf         # X1
├── 02_Floor_Plans.pdf             # A1 (full)
├── 03_3D_Visualization.pdf        # 4-6 rendered images
├── 04_Architecture_BOQ.pdf        # A5 simplified for owner
├── 05_System_Summary.pdf          # E2/S4 summary versions
├── 06_Total_Budget.xlsx           # Total cost summary
├── 07_Project_Timeline.pdf        # Gantt-style timeline
└── 08_Next_Steps_Guide.pdf        # What to do next
```

**Audience:** Owner

**Generation:** Per LOD milestone or on-demand

---

### 9.2 P2 — Engineer Package (ZIP)

**Contains:** Everything an engineer needs to verify and sign off.

```
P2_engineer_package_{run_id}.zip
├── 01_Project_Brief_and_Standards.pdf
├── 02_Single_Line_Diagram.pdf     # E1
├── 03_Load_Schedule.xlsx          # E2
├── 04_Lighting_RCP.pdf            # E3
├── 05_Receptacle_Plan.pdf         # E4
├── 06_AutoLISP_Plugin.lsp         # E5
├── 07_Pipe_Layout.pdf             # S1
├── 08_Fixture_Schedule.xlsx       # S2
├── 09_Pump_Tank_Calc.pdf          # S3
├── 10_Structural_Calc.pdf         # C1
├── 11_Rebar_Schedule.xlsx         # C2
├── 12_Load_Combinations.pdf       # C4
├── 13_Validation_Report.pdf       # X2
├── 14_DXF_Drawings/               # A2 — folder with R2010 + R2018
│   ├── proj_arch_v3.dxf
│   ├── proj_elec_v3.dxf
│   ├── proj_sani_v3.dxf
│   └── proj_civ_v3.dxf
├── 15_Audit_Trail.pdf             # X3 lite (audit summary)
├── 16_Standards_Compliance.pdf    # Cross-reference doc
└── 17_Engineer_Signoff_Form.pdf   # Pre-filled, ready to sign
```

**Audience:** Engineer (Thai-licensed PE)

**Generation:** Pre-signoff or on-demand

**Note:** Includes `16_Standards_Compliance.pdf` — a cross-reference showing which standard each calculation followed.

---

### 9.3 P3 — Contractor Package (ZIP)

**Contains:** Everything contractor needs to bid and build.

```
P3_contractor_package_{run_id}.zip
├── 01_Floor_Plans.pdf
├── 02_DXF_Drawings/
├── 03_Door_Schedule.xlsx
├── 04_Window_Schedule.xlsx
├── 05_Architecture_BOQ.xlsx       # Detailed
├── 06_Lighting_RCP.pdf            # For installation
├── 07_Receptacle_Plan.pdf
├── 08_Pipe_Layout.pdf
├── 09_Fixture_Schedule.xlsx
├── 10_Sanitary_BOQ.xlsx
├── 11_Concrete_BOQ.xlsx
├── 12_Rebar_Schedule.xlsx
├── 13_Material_Specifications.pdf
├── 14_Construction_Notes.pdf      # Important notes
├── 15_Quality_Standards.pdf       # Compliance refs
└── 16_Site_Constraints.pdf        # Setbacks, easements
```

**Audience:** Contractor (construction firm)

**Generation:** Post-signoff

**Restriction:** Cannot include audit trail, structural calc, engineering signoff form (those are engineer-only)

---

## 10. Document Generation Pipeline

### 10.1 The Pipeline

```
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│   BIM Model (in DB)                                         │
│       │                                                      │
│       │  document_engine reads from DB                      │
│       ▼                                                      │
│   Document Engine                                           │
│       │                                                      │
│       ├─ document_type registry  (knows what to render)    │
│       │                                                      │
│       │  for each document_type:                            │
│       ├─ data extractor          (model → IR — typed JSON) │
│       │                                                      │
│       ├─ calculation runner      (apply formulas)          │
│       │                                                      │
│       ├─ template selector       (per audience/output)     │
│       │                                                      │
│       ├─ renderer                (IR → PDF/XLSX/DXF/LSP)   │
│       │                                                      │
│       ▼                                                      │
│   File on disk + DB record                                  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 10.2 Module Map

```
backend/document_engine/
├── core/
│   ├── document_type.py          # Registry, base class
│   ├── ir.py                     # Intermediate representation (typed)
│   ├── data_extractor.py         # Model → IR
│   ├── template_selector.py      # Audience routing
│   ├── render_pipeline.py        # IR → output
│   ├── audit_tagger.py           # Embed audit tag
│   └── validation.py             # IR validation pre-render
│
├── architecture/
│   ├── floor_plans.py
│   ├── door_schedule.py
│   ├── window_schedule.py
│   └── boq.py
│
├── electrical/
│   ├── sld.py
│   ├── load_schedule.py
│   ├── lighting_rcp.py
│   ├── receptacle_plan.py
│   └── (autolisp.py is in cad_engine)
│
├── sanitary/
│   ├── pipe_layout.py
│   ├── fixture_schedule.py
│   ├── pump_tank_calc.py
│   └── boq.py
│
├── civil/
│   ├── structural_calc.py
│   ├── rebar_schedule.py
│   ├── boq.py
│   └── load_combinations.py
│
├── cross/
│   ├── summary_report.py
│   ├── validation_report.py
│   └── audit_pack.py
│
├── packages/
│   ├── owner.py
│   ├── engineer.py
│   └── contractor.py
│
├── renderers/
│   ├── pdf_renderer.py           # Pandoc + Tectonic (LaTeX)
│   ├── xlsx_renderer.py          # openpyxl with formulas
│   ├── dxf_renderer.py           # ezdxf
│   ├── lsp_renderer.py           # template-based
│   └── matplotlib_drawer.py      # SLD + custom diagrams
│
└── templates/
    ├── pdf/                       # Pandoc templates
    │   ├── floor_plan.tex
    │   ├── sld.tex
    │   └── ...
    ├── xlsx/                      # openpyxl templates
    └── lsp/                       # Jinja2 templates
```

### 10.3 Generation Sequence

```
1. User triggers "Regenerate all documents"  (or backend job)
   │
2. Backend creates a new design_run record
   - run_id assigned
   - audit tag computed: SCAFFOLD-RUN:{proj}:{spec}:run-{id}
   │
3. Document type registry queried for "all documents for this LOD"
   - LOD 200 → 12 documents
   - LOD 300 → 17 documents
   │
4. Per document:
   a. data_extractor reads model from DB (typed access)
   b. calculation_runner invokes formulas; results cached
   c. template_selector picks audience template
   d. renderer produces file:
      - PDF via Pandoc → LaTeX → tectonic → PDF/A
      - XLSX via openpyxl with formulas
      - DXF via ezdxf
      - LSP via Jinja2
   e. audit_tagger embeds tag in metadata
   f. file saved to S3/GCS bucket with naming convention
   g. DB record created in `documents` table:
      - status: live
      - generated_at: now
      - source_run_id: run_id
      - file_url: S3 URL
   │
5. WebSocket broadcasts `document.generated` to all subscribers
   │
6. Document Center UI updates immediately
```

### 10.4 Calculation Trace

Every calculation must be traceable back to:
1. Input value(s) used
2. Formula applied
3. Standard reference
4. Output value

Stored in `calc_results` table:

```sql
CREATE TABLE calc_results (
  id          UUID PRIMARY KEY,
  run_id      UUID NOT NULL,
  formula_id  TEXT NOT NULL,         -- e.g., "elec_demand_factor"
  standard    TEXT,                  -- e.g., "วสท. 2001-56 §4.3"
  inputs      JSONB,                 -- {load: 21000, df: 0.65}
  output      JSONB,                 -- {amperage: 65.9}
  duration_ms INT,
  created_at  TIMESTAMPTZ DEFAULT NOW()
);
```

This enables the audit pack to show exactly which formula was applied and why.

---

## 11. AutoLISP Bridge Specification

### 11.1 Overview

SCAFFOLD generates AutoLISP files (`.lsp`) that when loaded into AutoCAD, automate the insertion of SCAFFOLD-designed elements at correct coordinates.

### 11.2 What's in a SCAFFOLD LSP file

```
1. Header comment with audit tag
2. Block library import (or assumes available)
3. Layer creation (matches DXF)
4. Per discipline functions:
   - s_insert_lighting
   - s_insert_receptacles
   - s_insert_panel
   - s_insert_circuits
   - s_insert_pipes
   - s_insert_fixtures
   - s_insert_structural
5. Master function: s_insert_all
6. Auto-load function: s_load
7. Round-trip: s_export_to_scaffold (writes XDATA back)
```

### 11.3 Round-trip Capability

When engineer opens SCAFFOLD-generated DXF in AutoCAD and modifies:
- Each entity carries XDATA with `appid: "SCAFFOLD"` and `1000: object_id`
- Engineer's edits preserved if XDATA preserved
- LSP function `s_export_to_scaffold` writes a JSON file with all current XDATA
- User uploads JSON to SCAFFOLD; backend diffs and applies

### 11.4 Standards & Compatibility

```
AutoCAD version:    R2010 (AC1024) minimum, R2018 (AC1032) recommended
Encoding:           UTF-8 with BOM (LSP supports Thai characters)
Line ending:        CRLF (Windows)
Reactor:            None (passive script only — safer for engineer)
External deps:      None (block library in same folder or pre-loaded)
```

### 11.5 Block Library

SCAFFOLD ships a block library (separate `.dwg` file) containing:
- Architectural: door, window, stair symbols
- Electrical: lighting fixtures, outlets, panel symbols
- Sanitary: pipe symbols, fixtures
- Civil: column, beam, footing details

Engineer can:
- Use the library as-is
- Substitute their own blocks (LSP detects and warns)
- Modify blocks; SCAFFOLD validates compatibility on round-trip

### 11.6 Limitations

- LSP can't replace engineer judgment — it inserts; doesn't design
- No real-time sync with SCAFFOLD (manual round-trip)
- Can't override AutoCAD security restrictions (some commands disabled by default)
- Subject to AutoCAD version compatibility

---

## 12. Versioning & Audit

### 12.1 Document Lifecycle

```
preliminary ─→ for_review ─→ for_construction ─→ as_built
   LOD 100      LOD 200          LOD 350+         LOD 500
```

### 12.2 Document History

Every document is versioned. The same document type may have multiple versions:

```
proj-001/elec/load-schedule_v3_r0009.xlsx  ← current
proj-001/elec/load-schedule_v3_r0007.xlsx  ← archived
proj-001/elec/load-schedule_v2_r0005.xlsx  ← archived
proj-001/elec/load-schedule_v2_r0004.xlsx  ← archived
...
```

### 12.3 Stale Detection

```
last_synced_at = document.created_at
model_last_modified = max(object.last_modified)

if model_last_modified > last_synced_at:
    document.status = "stale"
    show "Regenerate" button
```

### 12.4 Audit Tag Resolution

```
SCAFFOLD-RUN:proj-001:v3:run-009

→ project: proj-001
   spec_version: v3
   run_id: 009
   
→ links to:
   project_specs(id=proj-001, version=3)
   design_runs(project_id=proj-001, run_id=9)
   user_brief(run_id=9)
   conversation_log(run_id=9)
   ai_decisions(run_id=9)
   calc_results(run_id=9)
   validation_results(run_id=9)
   documents(run_id=9)
   exports(run_id=9)
```

### 12.5 Liability Boundary

```
Generated by SCAFFOLD:
  ├── system defaults applied: 47 values
  ├── user-confirmed: 23 values
  ├── engineer-set: 0 values (until signoff)
  └── calculated: 89 values

Engineer signoff transfers liability:
  ├── what engineer signed: certified
  ├── what engineer didn't change but used: deemed accepted
  ├── what was disclosed but engineer ignored: still SCAFFOLD's fault
  └── what was outside scope: not SCAFFOLD's responsibility
```

---

## 13. Standards Reference Index

### 13.1 Thai Standards

| Code | Title | Used by |
|---|---|---|
| **วสท. 2001-56** | Thai Electrical Code (latest) | E1, E2 |
| **วสท. 1018-2557** | Building structural design | C1, C4 |
| **TIS 1018-2557** | Concrete reinforcement specifications | C2 |
| **TIS 1330-2546** | Daylight in residential rooms | A1, A4 |
| **TIS 24-2548** | Deformed bars | C1, C2 |
| **TIS 11-2553** | PVC insulated wires | E2 |
| **TIS 853** | Door dimensions | A3 |
| **TIS 22-2516** | Pipe sizing | S1, S2 |
| **TIS 1379-2545** | PE water tanks | S3 |
| **TIS 1995-2546** | Illumination levels | E3 |

### 13.2 International Standards

| Code | Title | Used by |
|---|---|---|
| **ACI 318-19** | Concrete design code | C1 |
| **ASCE 7-22** | Loads on buildings | C4 |
| **IEC 60617** | Electrical schematic symbols | E1 |
| **IEC 60884** | Outlet standards | E4 |
| **IEC 60898** | MCB standards | E2 |
| **IEC 61008** | RCD standards | E2 |
| **UPC 2018** | Uniform Plumbing Code | S1, S2 |

### 13.3 Royal Decree

```
Royal Decree BE 2522 (Building Act)
  §63 — Septic tank locations
  §72 — Setbacks
  §77 — Daylighting and ventilation
  §82 — Electrical safety
  §95 — Structural minimum requirements
```

### 13.4 Industry Conventions

- AutoCAD layer naming (per ANSI Z14.1, adapted to Thai)
- Pandoc/LaTeX page formatting (typographic standards)
- openpyxl XLSX (Office Open XML — backwards compat to Excel 2007+)

---

## 14. Document Generation Performance Targets

```
Floor plans (A1):       < 5 seconds
CAD drawings (A2):      < 8 seconds
Door schedule (A3):     < 1 second
Window schedule (A4):   < 1 second
Architecture BOQ (A5):  < 3 seconds

SLD (E1):               < 3 seconds
Load schedule (E2):     < 2 seconds
Lighting RCP (E3):      < 4 seconds per floor
Receptacle plan (E4):   < 4 seconds per floor
AutoLISP (E5):          < 2 seconds

Pipe layout (S1):       < 4 seconds per floor
Fixture schedule (S2):  < 1 second
Pump tank calc (S3):    < 2 seconds
Sanitary BOQ (S4):      < 3 seconds

Structural calc (C1):   < 10 seconds
Rebar schedule (C2):    < 3 seconds
Concrete BOQ (C3):      < 3 seconds
Load combinations (C4): < 2 seconds

Project summary (X1):   < 12 seconds
Validation report (X2): < 5 seconds
Audit pack (X3):        < 30 seconds (zipping)

Owner package (P1):     < 20 seconds (assembly)
Engineer package (P2):  < 35 seconds
Contractor package (P3):< 25 seconds

Regenerate all:         < 90 seconds (parallel)
```

---

## 15. Error Handling Strategy

### 15.1 Document Generation Failures

```
Failure type        Action
──────────────────  ──────────────────────────────────
Model incomplete    Status: "preliminary" with watermark
Calculation error   Generate placeholder, log to audit
Standard missing    Use most conservative default
Render failure      Fallback to text-only PDF, log error
File write failure  Retry 3x, then alert engineer
```

### 15.2 Per-Document Error Recovery

Each document specifies what to do when:
- Required data is missing
- Calculation produces invalid result
- Render output exceeds size budget
- Standard reference can't be resolved

See "Edge cases" subsection in each document spec above.

---

## 16. Versioning

```
v1.0  (2026-05)  Initial release
                 - 17 documents fully spec'd
                 - 3 audience packages
                 - Full structure for each
                 - Standards reference complete
                 - Generator module map

Pending v1.1:
  - Real Thai sample outputs (need stakeholder review)
  - LOD 350+ document spec details (Phase 2)
  - As-built (LOD 500) document specs
  - Multi-language output (English alt for export)
```

End of `SCAFFOLD_DOCUMENT_CATALOG.md`. Read in conjunction with:
- `SCAFFOLD_AI_COMMAND_GUIDE.md` — how AI creates the model these documents express
- `SCAFFOLD_ENGINEER_HANDOFF.md` — how documents reach the engineer for signoff
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — backend architecture
- `SCAFFOLD_01_formula_registry.txt` — calculation specifications

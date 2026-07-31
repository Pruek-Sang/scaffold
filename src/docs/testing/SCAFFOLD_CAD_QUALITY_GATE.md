# SCAFFOLD — CAD Quality Gate (Phase 24 Ceiling)

**Document:** `SCAFFOLD_CAD_QUALITY_GATE.md`
**Created:** 2026-05-22
**Status:** LOCKED v1.0 — documentation only (no code/test changes)
**Audience:** Cipher (implementer), reviewer, engineer-of-record, CD
**Closes:** the documentation gap between "DXF opens and looks shaped right" and
            "DXF passes parser-readable CAD quality acceptance an engineer can take over"
**Builds on (does NOT replace):**
   - `SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` (model, refactor, layers, multi-floor)
   - `SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md` (output/source/parser/verdict)
   - `SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md` Parts 1-2 (LOD 300 per document)
   - `SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md` (tiering, GeneratorInput)
   - `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` (Part B hardening:
     combined discipline CAD, canonical layers/lineweights, entity XDATA,
     fixed-scale DIMSTYLE, title block, and proof package locks)

---

## 0. Completeness Contract (read first — audited at the end)

```
This doc is the Phase 24 CAD QUALITY CEILING. It writes the LOD 300 bar as
MUST acceptance — not as @future. (A real run may verdict PRELIMINARY/NEEDS_DATA
if source data is absent; the bar itself is locked here.)

REQUIRED SECTIONS (Self-Audit proves each):
  [ ] 1 Status / Scope / Non-goals
  [ ] 2 Definitions
  [ ] 3 Existing Contract Summary
  [ ] 4 Gap Closure
  [ ] 5.1 Scale Proof          [ ] 5.2 Dimension Correctness
  [ ] 5.3 Dimension Count      [ ] 5.4 Arrowheads / Ticks
  [ ] 5.5 DIMSTYLE Lock        [ ] 5.6 Lineweight Convention
  [ ] 5.7 Title Block          [ ] 5.8 Scale Bar
  [ ] 6 One-House Package Requirements
  [ ] 7 Document-Specific (FLR-PLAN-DXF, A6, A7, X3)
  [ ] 8 Parser-Readable Acceptance
  [ ] 9 Cross-Artifact Consistency
  [ ] 10 Status Rules
  [ ] 11 Test Promotion Plan
  [ ] 12 Acceptance Matrix
  [ ] 13 Cipher Implementation Handoff
  [ ] 14 Open Questions / Decisions Needed
  [ ] Completeness Contract (this box)
  [ ] Glossary
  [ ] Self-Audit (machine-checked)

WORDING DISCIPLINE (used throughout):
   MUST   = blocks acceptance (CD red on violation)
   SHOULD = recommended quality; non-blocking but reviewed
   MAY    = optional display preference
   "implemented" appears only when current code/test evidence is cited.
   Surfaces already coded but not yet accepted = "implemented surface,
   needs acceptance promotion" — never PASS.
   Source derived from brief defaults = PRELIMINARY, never VERIFIED LOD 300.
```

---

## 1. Status / Scope / Non-Goals

### 1.1 Status

```
Documentation-only addendum. NO code edits. NO test-evidence edits.
NO LOD 300 PASS claim is made by this document; this document DEFINES the bar.

This is the Phase 24 ceiling. Anything below the bar = PRELIMINARY at best.
Anything above = LOD 300 PASS_WITH_EVIDENCE (subject to §10 status rules).
```

### 1.2 In Scope

```
Quality dimensions of CAD deliverables that current docs left as text labels:
   - scale ratio proof (paperspace viewport, scale bar pixel check, label)
   - dimension correctness (source → expected → DXF measurement, tolerance mm)
   - DIMSTYLE lock (text height, arrow size, offset, precision)
   - lineweight convention (per layer)
   - arrowheads / ticks (terminator style)
   - title block fields and layout
   - scale bar geometry
   - parser-readable evidence (ezdxf / pypdf / JSON shape)
   - cross-artifact consistency (BIM source ↔ PDF label ↔ DXF DIMENSION)
   - one-house package proof (ZIP/manifest/lineage)
   - per-document specifics (FLR-PLAN-DXF, A6, A7, X3)
```

### 1.3 Non-Goals (NOT in this doc)

```
- Implementation code (Cipher will do per §13)
- Modifying existing tests or evidence files
- Marking any current artifact as LOD 300 PASS
- Replacing the prior DXF specs — this doc EXTENDS them
- DWG conversion specifics (deferred per Composition v2 §1.3)
- Visual aesthetic taste (covered by Visual QA + Manual Gate elsewhere)
```

---

## 2. Definitions

| Term | Meaning |
|---|---|
| **one-house model** | The single canonical model per design_run; the source of truth (Composition v2 §1.0) |
| **floor DXF** | One composite DXF per floor; all disciplines, layers (Composition v2 §3.4) |
| **view** | A document export (PDF/DXF/XLSX); many views = one model (Composition v2 §1.0) |
| **modelspace** | The infinite mm coordinate canvas where geometry is drawn |
| **paperspace layout** | A sheet (with title block) containing viewport(s) into modelspace |
| **viewport** | A scaled window in paperspace showing modelspace at a specific scale |
| **viewport scale** | The ratio modelspace_unit : paperspace_unit (e.g., 1:50 = 50mm : 1mm) |
| **DIMSTYLE** | DXF dimension style: text height, arrow, offset, units, precision |
| **DIMASZ** | DIMSTYLE arrow size variable (in DXF: dim arrow length in drawing units) |
| **DIMTXT** | DIMSTYLE text height variable |
| **DIMEXO** | DIMSTYLE extension line offset from origin |
| **DIMEXE** | DIMSTYLE extension line extension beyond dim line |
| **DIMDEC** | DIMSTYLE decimal precision for primary units |
| **lineweight** | Layer plot weight (DXF: `lineweight` attribute, 1/100 mm; e.g., 25 = 0.25mm) |
| **source_status** | enum: `verified` \| `preliminary` \| `needs_data` (Test Contract v2 §5.2.2) |
| **LOD claim** | A region/document's level of development claim (200 / 300) |
| **PASS_WITH_EVIDENCE** | Top verdict (§10): source + consumed + parser-proven + artifact attached |
| **LOD_200_ONLY** | Drawn at design-development depth; not buildable yet |
| **engineer-takeover-ready** | Sufficient for an engineer-of-record to adjust and sign, not "schematic preview" |

---

## 3. Existing Contract Summary (what prior docs already require)

```
This document does NOT restate the rules below — it extends them. Cipher must
read the prior docs first; this is a quick map of what's already locked.

(A) One-house model (Composition v2)
   - one canonical model per design_run; exports = views
   - DXF default = composite per floor in a ZIP with manifest.json
   - composite = within a floor; per-floor = across floors; split by floor only
   - audit XDATA "SCAFFOLD" on every floor file

(B) Basic DXF format (Composition v2 §2.5, §3.1)
   - AC1024 (R2010)
   - $INSUNITS = 4 (millimeters)
   - canonical layer set (A-WALL / A-DOOR / A-ROOM / A-DIMS / E-* / S-* / X-*)
   - no entities on layer "0"
   - audit tag matches SCAFFOLD-RUN:{project}:v{ver}:run{run}:exp{export}

(C) LOD model (Detail Spec)
   - LOD 200 = design development; LOD 300 = buildable construction
   - element counts: A1 dim strings ≥ 4 (2 overall + 2 detail); per §3 of Detail Spec
   - target LOD 300 per drawing-type document

(D) source_status + verdict (Test Contract v2)
   - SourceStatus enum (verified / preliminary / needs_data) — MUST be honest
   - 5-verdict roll-up (PASS / PRELIMINARY / NEEDS_DATA / FAIL / @future)
   - skip ≠ proof (§5.6.2) — current skip = FAIL for coverage
   - verdict.json post-CD gate (§5.11) — green pytest ≠ acceptance

(E) Existing limitation (acknowledged)
   - matrix/Graphify maps coverage SURFACES, not runtime proof
   - golden validators ≠ post-deploy live proof
   - current post-deploy file-open proves parseability + some semantic text;
     it does NOT prove drafting correctness, scale fidelity, or cross-artifact
     consistency. THAT is what this addendum requires next.
```

---

## 4. Gap Closure (the exact list this addendum closes)

```
GAP                                              CLOSED BY     STATUS BAR
──────────────────────────────────────────────────────────────────────────
G1  scale "1:50" is only a text label; no       §5.1          MUST
    paperspace viewport / scale bar proof
G2  dimension VALUE not mapped to a source       §5.2          MUST
    field with a tolerance in mm
G3  dimension COUNT lacks per-floor / per-sheet  §5.3          MUST
    / per-discipline breakdown
G4  arrowhead / tick style not specified         §5.4          MUST
G5  DIMSTYLE not locked (name, sizes, precision) §5.5          MUST
G6  lineweight not assigned per layer (only      §5.6          MUST
    color + linetype existed)
G7  title block field list + layer + parser      §5.7          MUST
    proof not defined
G8  scale bar geometry + readback not defined    §5.8          MUST
G9  cross-artifact consistency (BIM/source ↔     §9            MUST
    PDF label ↔ DXF DIMENSION) lacked schema +
    matching IDs + evidence JSON shape
G10 parser-readable acceptance JSON shape +      §8            MUST
    ezdxf/pypdf check list not collected
G11 status taxonomy did not distinguish          §10           MUST
    LOD_200_ONLY vs PRELIMINARY vs
    PASS_WITH_EVIDENCE explicitly
G12 test promotion path local→golden→live not    §11           SHOULD
    written
```

---

## 5. CAD Quality Requirements (the bar)

### 5.0a source_status Honesty Lock

```
A floor, sheet, or discipline region MUST NOT be marked
source_status="verified" unless ALL of the following are true:

   1. manifest building_id is a real building/source id and is NOT equal to
      design_run_id.
   2. Every acceptance DIMENSION carries dim_id XDATA (appid SCAFFOLD).
   3. Every acceptance DIMENSION uses a SCAFFOLD-DIM-* style.
      DIMSTYLE "Standard" or "ISO-25" on an acceptance dimension is
      FAIL_CONTRACT.
   4. dim_source_map_floor-{N}.json is present, referenced in manifest.proofs,
      and hash-matched.
   5. A live/post-deploy parser asserted the above on a fresh artifact.

If any condition fails, the maximum honest value is "preliminary". If the
source model is absent, the value is "needs_data" with the exact missing path.

The current-state probe under scratch/cad-quality-current-state/artifacts/ is a
snapshot of gaps, not live proof. It MUST NOT be cited as PASS_WITH_EVIDENCE.
```

### 5.1 Scale Proof — beyond a text label (G1)

```
PROBLEM: today scale "1:50" / "1:100" is a TEXT label only. A wrong drawing
could carry a correct label. That is not proof.

REQUIREMENT (LOD 300 ceiling):

MUST (blocks acceptance):
   1. Each FLR-PLAN-DXF MUST contain at least one paperspace layout with
      a VIEWPORT into modelspace.
   2. That viewport's scale ratio MUST equal the declared scale (1:50 or
      1:100) WITHIN 0.5% tolerance. (Computed via ezdxf: viewport.dxf.scale
      or view_height / drawing_height.)
   3. The scale label text MUST match the viewport's actual scale.
      Mismatch ⇒ FAIL_CONTRACT.
   4. A SCALE BAR (graphic) MUST exist on layer X-TBLK or A-ANNO with
      a labeled length that, measured in modelspace mm and divided by the
      scale ratio, equals the labeled length within 1% tolerance.

SHOULD:
   - Each sheet declares the scale near the title block (text height ≥ 3.5 mm).
   - Modelspace itself is unitless (entities at real mm); only viewports
     impose scale.

MAY:
   - Multiple viewports at different scales on one sheet (a key plan + a
     detail at 1:20). Each viewport MUST satisfy the rule independently.

PARSER PROOF (§8): ezdxf reads layout viewports; assert ratio == declared.
```

### 5.2 Dimension Correctness — source → expected → DXF (G2)

```
PROBLEM: a DIMENSION entity may render text "4000" while measuring 3850mm.
A label alone is not the measurement; the DIMENSION's measurement attribute is.

REQUIREMENT:

MUST:
   1. Each dimension entity in a FLR-PLAN-DXF MUST have a defined SOURCE
      MAP entry: (source field) → (expected value mm) → (DXF DIMENSION
      measurement). Tolerance = ±1 mm for room/wall; ±5 mm for overall.
   2. The DXF DIMENSION's `measurement` (computed) MUST equal expected
      within tolerance. Mismatch ⇒ FAIL_CONTRACT.
   3. The DXF DIMENSION's `text override` (if any) MUST equal the rendered
      measurement (no fake "4000" over a 3850mm gap). If text is auto, ok.
   4. Source map example (parser uses this JSON; see §9):
      {
        "dim_id": "A1-F1-OVR-X",          # overall width X, floor 1
        "source": "building.floor[1].footprint.width_mm",
        "expected_mm": 8000,
        "tolerance_mm": 5
      }

SHOULD:
   - Approximate sources (derived from brief defaults) emit dim entries with
     `source_status: "preliminary"` → not LOD 300 PASS for dimensions.

NEVER (FAIL_CONTRACT):
   - A dim text overriding the true measurement to a different number.
   - A dim claiming "verified" when the source field is missing.
```

### 5.3 Dimension Count — expanded breakdown (G3)

```
Detail Spec §3 already gave a count contract. This expands it for the CAD
quality gate at the levels Cipher must assert.

PER FLOOR (FLR-PLAN-DXF):
   MUST  ≥ 2 OVERALL dim strings (one X, one Y)
   MUST  ≥ 2 DETAIL dim strings (room widths, openings)
   MUST  every named room has at least 1 W or L dim within or adjacent
   SHOULD per-opening dim where Opening data is verified
   SHOULD column-grid dim where grid is verified

PER A6 SECTION SHEET:
   MUST  ≥ 1 overall HEIGHT dim
   MUST  ≥ 1 floor-to-floor dim per floor cut
   MUST  ≥ 1 ceiling-clear-height dim per cut room

PER A7 ROOF PLAN:
   MUST  overall roof bounding dim (X and Y)
   MUST  pitch label on every roof plane (slope or angle)
   SHOULD eave/overhang dim

PER X3 SITE PLAN:
   MUST  4 setback dims (front/rear/L/R)
   MUST  lot boundary dim (X and Y)
   SHOULD building-to-property-line dim each side

PER DISCIPLINE (informational on the same FLR-PLAN-DXF):
   Electrical/Sanitary MAY add their own annotations on E-*/S-* layers but
   MUST NOT duplicate architectural dims (avoid contradictory text).

MINIMUM vs LOD 300:
   The MUSTs above are the LOD 300 ceiling.
   Running below MUST count → verdict drops to PRELIMINARY or LOD_200_ONLY.
```

### 5.4 Arrowheads / Ticks — terminator style (G4)

```
DXF DIMENSION terminators are controlled by DIMSTYLE (DIMASZ, DIMBLK).
The Phase 24 ceiling locks ONE style across all SCAFFOLD CAD output.

REQUIRED:

MUST:
   - Terminator type: ARCHITECTURAL TICK (45° tick), DXF DIMBLK = "OBLIQUE",
     OR closed filled arrow DIMBLK = "CLOSEDFILLED". Choose one project-wide.
     SCAFFOLD locks: OBLIQUE (architectural tick) for plans.
   - Terminator size DIMASZ = 2.5 mm (in modelspace mm; at 1:50 prints ≈ 1.25mm).
   - Terminators on the SAME LAYER as the DIMENSION (A-DIMS).

SHOULD:
   - Section/elevation dims MAY use CLOSEDFILLED (filled arrow) for clarity
     of long-distance dims; if so, the DIMSTYLE is a named variant
     (see §5.5 SCAFFOLD-DIM-ELEV).

NEVER:
   - Mixed terminator styles within one DIMSTYLE.
   - Custom block terminators not in {OBLIQUE, CLOSEDFILLED}.

PARSER PROOF (§8):
   For each DIMENSION entity, read its DIMSTYLE; assert DIMBLK and DIMASZ
   match. ezdxf: `dim.dxf.dimstyle` → `doc.dimstyles.get(name)` → dxf attrs.
```

### 5.5 DIMSTYLE Lock (G5)

```
REQUIRED DIMSTYLES (Cipher creates exactly these — names locked):

NAME                  USE                  DIMTXT  DIMASZ  DIMEXO  DIMEXE  DIMDEC  DIMBLK
─────────────────────────────────────────────────────────────────────────────────────────
SCAFFOLD-DIM-PLAN     A1 / A7 / X3 plans   2.5 mm  2.5 mm  0.625   1.25    0       OBLIQUE
SCAFFOLD-DIM-ELEV     A2 / A6 elevations   2.5 mm  3.0 mm  0.625   1.25    0       CLOSEDFILLED
SCAFFOLD-DIM-DETAIL   detail (1:20 etc.)   1.8 mm  1.8 mm  0.5     1.0     0       OBLIQUE

(values in MODELSPACE mm — at 1:50 paperspace, DIMTXT 2.5 → 0.05mm on paper,
 so use DIMSCALE = 50 in the layout-scaled DIMSTYLE, OR use annotation-scale.)

OTHER DIMSTYLE VALUES (all 3 inherit):
   DIMTAD = 1          (text ABOVE the dim line — architectural)
   DIMLUNIT = 2        (decimal)
   DIMZIN = 8          (suppress trailing zeros)
   DIMSE1 = 0, DIMSE2 = 0  (extension lines drawn)
   DIMTXSTY = "Sarabun" or fallback English font that supports Thai room names
   DIMCLRD = 256       (BYLAYER — color from A-DIMS)
   DIMCLRE = 256       (BYLAYER)
   DIMCLRT = 256       (BYLAYER)

MEASUREMENT REFERENCE:
   MUST measure from EXTERIOR FACE of walls (standard Thai residential CD).
   Centerline measurement requires explicit override; not default.

MUST (acceptance):
   - Every DIMENSION entity's `dim.dxf.dimstyle` is one of the 3 names above.
   - Foreign DIMSTYLEs (default "STANDARD", legacy "ISO-25") → FAIL_CONTRACT.

SHOULD:
   - Project-name prefix on DIMSTYLE (`SCAFFOLD-…`) to prevent collision when
     engineer xrefs the file into their own DWG.
```

### 5.6 Lineweight Convention — extends Composition v2 §3.1 (G6)

```
The composition layer table had Color + Linetype; this adds LINEWEIGHT.
Lineweight values are DXF integer hundredths of mm (e.g., 25 = 0.25 mm).

LAYER            COLOR  LINETYPE      LINEWEIGHT   ROLE (weight rationale)
──────────────────────────────────────────────────────────────────────────────
A-WALL           7      CONTINUOUS    50 (0.50mm)  heaviest plan element
A-WALL-HATCH    7      hatch         (n/a — fill)  (no stroke weight)
A-DOOR           4      CONTINUOUS    25 (0.25mm)  medium
A-WIND           5      CONTINUOUS    25 (0.25mm)  medium
A-ROOM           3      CONTINUOUS    18 (0.18mm)  light (text/label borders)
A-DIMS           3      CONTINUOUS    13 (0.13mm)  lightest visible (dims+text)
A-FIXT           6      CONTINUOUS    18 (0.18mm)  light
A-ANNO           7      CONTINUOUS    13 (0.13mm)  lightest (notes/legend)
A-GRID           4      CENTER        13 (0.13mm)  light (grid centerlines)
E-LITE           2      CONTINUOUS    25 (0.25mm)  medium
E-POWR           5      CONTINUOUS    25 (0.25mm)  medium
E-CIRC           1      DASHED        18 (0.18mm)  light (circuit lines)
S-PIPE           5      CONTINUOUS    35 (0.35mm)  medium-heavy; CW/HW/DR by pipe_type XDATA
S-VENT           4      DASHED2       25 (0.25mm)  vent stacks / risers
S-FIXT           6      CONTINUOUS    18 (0.18mm)  light
S-TEXT           6      CONTINUOUS    13 (0.13mm)  pipe labels
X-TBLK           7      CONTINUOUS    35 (0.35mm)  medium-heavy (frame)
X-NORT           7      CONTINUOUS    25 (0.25mm)  medium
DEFPOINTS        7      CONTINUOUS    0 (no plot)  non-plot

HIERARCHY RULE (rationale):
   walls (0.50) > pipes (0.35) ≈ title frame (0.35) > openings/devices/vents (0.25)
   > grid/circuits/labels (0.18) > dims/annotations (0.13)
   Walls MUST be heavier than dimensions (readability).

MUST:
   - Every layer in the table is created with its declared lineweight.
   - Entities use `lineweight=-1` (BYLAYER) — they inherit, not override.
   - DXF header HEADER_INSERT $LWDISPLAY = 1 (lineweight display ON).

PARSER PROOF (§8):
   ezdxf: `doc.layers.get(name).dxf.lineweight` MUST equal table value.
   Random entity sample: `e.dxf.lineweight == -1` (BYLAYER) for at least
   95% of geometry entities; explicit overrides only on legend examples.
```

### 5.7 Title Block — fields and layer (G7)

```
A title block is not optional and not free-form. Locked fields below.

REQUIRED FIELDS (every paperspace layout's title block):

field_key             content                              source
──────────────────────────────────────────────────────────────────────────────
project_code          short code (e.g., "PRJ-2026-001")    spec.project_code
project_name          full name                            spec.project_name
sheet_number          "A1-01" / "A6-02" / "X3-01" ...      generator (sheet id)
drawing_title         "FLOOR PLAN - LEVEL 1" / ...         per document type
scale                 "1:50" / "1:100" / etc.              viewport scale (§5.1)
date                  ISO date (YYYY-MM-DD)                generation date
audit_tag             SCAFFOLD-RUN:{p}:v{v}:run{r}:exp{e}  Canonical §1.5
design_run_id         <uuid>                               run lineage
export_id             <uuid>                               export lineage
source_status         verified | preliminary | needs_data  §5.2 (worst region)
lod_status            "LOD 200" / "LOD 300"                document declaration

REQUIRED LAYER & LAYOUT:
   - Title block geometry on layer X-TBLK (line/frame: lineweight 0.35).
   - Title block text on layer X-TBLK (text height ≥ 2.5 mm paperspace).
   - Lives in PAPERSPACE layout, NOT modelspace.
   - Each layout has its own title block (multi-sheet projects).

PARSER-READABLE PROOF (§8):
   Title text MUST be searchable by field_key tags. Two acceptable encodings:
   (a) MTEXT entries with predictable text patterns ("Sheet: A1-01") parsable
       by regex; OR
   (b) ATTRIB / ATTDEF on a single TITLEBLOCK BLOCK insert; ezdxf can list
       attribs by tag. (Preferred: more robust.)

MUST:
   - All 10 fields present on every layout.
   - source_status value is one of the enum (§5.2 of Test Contract v2).
   - audit_tag matches Canonical §1.5 regex.
   - Missing any required field → FAIL_CONTRACT.
```

### 5.8 Scale Bar — geometry and readback (G8)

```
A graphical scale bar lets a reader verify scale even after print/scan.
This is also a PARSER cross-check on §5.1.

REQUIRED:

MUST:
   - One scale bar entity per paperspace layout.
   - Layer: X-SCBAR (locked by `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` Part B).
   - Geometry: a row of N segments (N = 5), each labeled at the boundary.
   - Total bar length in MODELSPACE mm divided by viewport scale =
     labeled total length (e.g., "0  1  2  3  4  5 m" at scale 1:50 →
     5000 mm modelspace → 100 mm paper).
   - Tolerance 1% between geometry-measured length and label.

SHOULD:
   - Subdivisions visually clear (alternating filled/hollow boxes is standard).
   - Label units stated ("m" or "mm").

PARSER PROOF (§8):
   Find the scale bar BLOCK or LWPOLYLINE; measure overall bounding length;
   read label text; assert ratio matches viewport scale within 1%.
```

---

## 6. One-House Package Requirements (G — already locked, repeated for proof shape)

```
This restates Test Contract v2 §5.1.1 + §5.9 in MUST language for the
Phase 24 ceiling. Cipher's parser tests check these as a bundle.

ZIP STRUCTURE (one house ZIP):
   dxf/floor-1.dxf, floor-2.dxf, floor-3.dxf (as applicable)
   manifest.json

MUST (every house ZIP):
   1. manifest.floor_count == count of dxf/ files == max floor_number.
   2. Each floors[i].dxf_file exists in the ZIP.
   3. Each floors[i].sha256 == hash of that file.
   4. manifest.building_id is present AND != manifest.design_run_id.
   5. All ZIP entries share the same project_id / spec_version /
      design_run_id / building_id lineage (no foreign files).
   6. Each floor DXF carries XDATA with the same audit_tag.
   7. No missing or duplicate floors (1..N contiguous).
   8. Combined-mode (single DXF, side-by-side) → floor bboxes disjoint,
      ≥ 5000 mm gap between adjacent floors. Stacking → FAIL_CONTRACT.

PARSER PROOF (§8):
   The parser test reads manifest.json, opens each DXF with ezdxf, asserts
   lineage XDATA, recomputes hashes, checks Mode 2 bbox disjointness.
```

---

## 7. Document-Specific Requirements

### 7.1 FLR-PLAN-DXF (per floor)

```
MUST:
   - All §5 quality requirements met (scale / dim / DIMSTYLE / lineweight /
     title block / scale bar / arrows).
   - Composite content: A-* always; E-* and S-* if source_status permits.
   - Wall-face dimension measurement (§5.5).
   - Title block field source_status = worst region on the floor.

SHOULD:
   - Section markers (A-A / B-B) pointing to A6 sheets.
   - Door/window tags where Opening source is verified.

VERDICT (per §10):
   PASS_WITH_EVIDENCE only if: all §5 MUSTs met + all source rows in §5.2
   map are present (verified) + parser asserts pass + artifact attached.
```

### 7.2 A6 Sections

```
MUST:
   - Two sections minimum (A-A, B-B); B-B cuts the stair.
   - DIMSTYLE = SCAFFOLD-DIM-ELEV.
   - FFL labels every floor; ceiling-clear-height label every cut room.
   - Wall poché on cut walls (A-WALL-HATCH).
   - Foundation visible below ground line.

SHOULD:
   - Roof structure schematic visible above top floor.

NOTE (honest scope):
   A6 LOD 300 needs a section-cut and assembly model that current code
   does not yet provide (per Generator Impl Guide §4.6 + §9). The MUSTs
   above remain the bar; runs without the model verdict NEEDS_DATA,
   not faked PASS.
```

### 7.3 A7 Roof Plan

```
MUST:
   - Roof outline (footprint + eave overhang).
   - Slope arrow + pitch label per roof plane.
   - Downspout positions (≥ 2).
   - Ridge / valley / hip lines (geometry) — not "gable" text only.
   - Overhang dimension.

NOTE: requires roof model (per Generator Impl Guide §4.7). Until then,
   verdict NEEDS_DATA; text-only "gable" → NEEDS_DATA, never VERIFIED.
```

### 7.4 X3 Site Plan

```
MUST:
   - Lot boundary with X and Y dimensions.
   - Building footprint positioned with 4 setback dimensions.
   - Setback compliance table (4 rows, PASS/FAIL each per Thai code).
   - North arrow (≥ 25 mm modelspace at 1:200).
   - FAR + building height notes.

ASSUMPTION POLICY:
   Rectangular lot from spec.site.land_area is acceptable IF marked
   "assumed rectangular lot (NEEDS_DATA: real boundary)" in title or
   note text. Verdict = PRELIMINARY until real boundary present.
```

---

## 8. Parser-Readable Acceptance

### 8.1 ezdxf checks (per FLR-PLAN-DXF)

```python
# INTENT (Cipher to implement — NOT existing code):
#   For every house ZIP processed by post-deploy CD, run these checks.
#   Emit per-check pass/fail into verdict.json (Test Contract v2 §5.11).

def assert_cad_quality(dxf_path: str, manifest_floor: dict) -> list[dict]:
    """Returns list of {check, status, detail} entries for verdict.json."""
    doc = ezdxf.readfile(dxf_path)
    out = []

    # §1.6 / Composition v2 fundamentals
    out.append(_check("dxf.version_R2010", doc.dxfversion == "AC1024"))
    out.append(_check("dxf.units_mm", doc.header.get("$INSUNITS") == 4))

    # §5.1 scale via paperspace viewport
    for layout in doc.layouts:
        if layout.name == "Model":
            continue
        vps = layout.viewports()              # paperspace viewports
        for vp in vps:
            ratio = _viewport_scale(vp)        # helper: vp.dxf.scale or H ratio
            declared = _read_title_block_field(layout, "scale")
            out.append(_check(
                f"scale.viewport_matches_label[{layout.name}]",
                _scale_match(ratio, declared, tol=0.005)))

    # §5.2 dimension correctness — source_map.json drives expected values
    src_map = _load_source_map(manifest_floor)
    for dim in doc.modelspace().query("DIMENSION"):
        dim_id = dim.get_xdata_or_none("SCAFFOLD", "dim_id")
        if dim_id in src_map:
            expected = src_map[dim_id]["expected_mm"]
            tol = src_map[dim_id]["tolerance_mm"]
            actual = dim.measurement                 # ezdxf computes mm
            out.append(_check(
                f"dim.value[{dim_id}]",
                abs(actual - expected) <= tol,
                detail={"expected": expected, "actual": actual, "tol": tol}))

    # §5.3 dim count
    dims_on_a_dims = list(doc.modelspace().query("DIMENSION[layer=='A-DIMS']"))
    out.append(_check("dim.count.overall+detail",
                      _count_overall(dims_on_a_dims) >= 2
                      and _count_detail(dims_on_a_dims) >= 2))

    # §5.4 / §5.5 DIMSTYLE
    valid_styles = {"SCAFFOLD-DIM-PLAN", "SCAFFOLD-DIM-ELEV", "SCAFFOLD-DIM-DETAIL"}
    foreign = [d for d in dims_on_a_dims if d.dxf.dimstyle not in valid_styles]
    out.append(_check("dim.dimstyle_locked", not foreign,
                      detail={"foreign": [d.dxf.dimstyle for d in foreign[:3]]}))

    # §5.6 lineweight per layer
    expected_lw = _expected_lineweights()        # from §5.6 table
    bad_lw = [(n, l.dxf.lineweight)
              for n, l in doc.layers.items()
              if n in expected_lw and l.dxf.lineweight != expected_lw[n]]
    out.append(_check("layers.lineweight_match", not bad_lw,
                      detail={"mismatches": bad_lw[:5]}))

    # §5.7 title block — required fields
    for layout in (l for l in doc.layouts if l.name != "Model"):
        missing = _missing_title_block_fields(layout)
        out.append(_check(f"titleblock.fields[{layout.name}]", not missing,
                          detail={"missing": missing}))

    # §5.8 scale bar
    for layout in (l for l in doc.layouts if l.name != "Model"):
        bar = _find_scale_bar(layout)
        ok = bar and _scale_bar_geometry_matches_label(bar, tol=0.01)
        out.append(_check(f"scalebar[{layout.name}]", bool(ok)))

    return out
```

### 8.2 pypdf checks (for FLR-PLAN-PDF or any PDF paired with DXF)

```python
# INTENT (Cipher to implement):
def assert_pdf_pair(pdf_path: str, dxf_quality: list[dict]) -> list[dict]:
    out = []
    text = _extract_pdf_text(pdf_path)
    # Title block fields visible in PDF
    for f in ["project_code", "scale", "sheet_number", "audit_tag", "source_status"]:
        out.append(_check(f"pdf.titleblock.{f}",
                          _title_field_present(text, f)))
    # Scale label in PDF == scale label in DXF
    out.append(_check("pdf.scale_label_matches_dxf",
                      _scale_label(text) == _dxf_scale_from(dxf_quality)))
    # No mojibake (Thai room names render correctly)
    out.append(_check("pdf.no_mojibake", not _has_mojibake(text)))
    return out
```

### 8.3 Evidence JSON Shape (what CD reads)

```json
{
  "schema": "scaffold.cad_quality/1",
  "design_run_id": "<uuid>",
  "export_id": "<uuid>",
  "building_id": "<uuid>",
  "house_verdict": "PASS_WITH_EVIDENCE | LOD_200_ONLY | PRELIMINARY | NEEDS_DATA | FAIL_CONTRACT",
  "lod_claim": "LOD 300",
  "floors": [
    {
      "floor_number": 1,
      "dxf_file": "dxf/floor-1.dxf",
      "sha256": "<hex>",
      "source_status": "verified",
      "checks": [
        {"check": "dxf.version_R2010", "status": "PASS"},
        {"check": "scale.viewport_matches_label[A1-01]", "status": "PASS",
         "detail": {"viewport_ratio": 0.02, "label": "1:50"}},
        {"check": "dim.value[A1-F1-OVR-X]", "status": "PASS",
         "detail": {"expected": 8000, "actual": 8000, "tol": 5}},
        {"check": "dim.dimstyle_locked", "status": "PASS"},
        {"check": "layers.lineweight_match", "status": "PASS"},
        {"check": "titleblock.fields[A1-01]", "status": "FAIL",
         "detail": {"missing": ["source_status"]}}
      ],
      "verdict": "FAIL_CONTRACT"
    }
  ],
  "skipped_current_tests": [],
  "generated_at": "<iso>"
}
```

```
RULE: house_verdict = WORST floor verdict.
   A single floor FAIL_CONTRACT → whole house FAIL_CONTRACT.
   No "average pass"; the gate is conjunctive (Test Contract v2 §5.6.1).
```

---

## 9. Cross-Artifact Consistency (BIM/source ↔ PDF ↔ DXF)

```
The most expensive bug class: PDF says 4000, DXF says 3850, source says 4100.
A test catches it only if the THREE are joined by a shared key.

SCHEMA (the source-of-truth map Cipher emits during generation):

dim_source_map.json    (one per floor, attached to the export)
{
  "schema": "scaffold.dim_source_map/1",
  "design_run_id": "<uuid>",
  "floor_number": 1,
  "entries": [
    {
      "dim_id": "A1-F1-OVR-X",                          # unique key
      "kind": "overall",
      "axis": "X",
      "source": "building.floor[1].footprint.width_mm",
      "expected_mm": 8000,
      "tolerance_mm": 5,
      "source_status": "verified"
    },
    {
      "dim_id": "A1-F1-RM-BED1-W",
      "kind": "room_dim",
      "axis": "X",
      "source": "rooms[bedroom_1].width_m * 1000",
      "expected_mm": 3500,
      "tolerance_mm": 1,
      "source_status": "verified"
    }
    // ... per dimension
  ]
}

MATCHING KEY:
   dim_id is shared across BIM data emission, DXF DIMENSION (via XDATA
   "SCAFFOLD" / appdata key "dim_id"), and PDF label (encoded near the
   dim text, e.g., MTEXT id or PDF metadata).

CROSS-CHECK ALGORITHM (Cipher implements):

   for each entry in dim_source_map.json:
     bim_val   = entry.expected_mm
     dxf_dim   = locate DIMENSION by xdata dim_id in floor-N.dxf
     dxf_val   = dxf_dim.measurement
     pdf_val   = locate label in floor-N.pdf with the same dim_id token
     # 3-way agreement:
     assert abs(dxf_val - bim_val) <= entry.tolerance_mm     # DXF==BIM
     assert pdf_label_text_matches(pdf_val, dxf_val)         # PDF==DXF
     # → therefore PDF==BIM

PASS / FAIL / NEEDS_DATA behavior:
   PASS         : all 3 agree within tolerance.
   FAIL_CONTRACT: any pair disagrees beyond tolerance → CD red.
   NEEDS_DATA   : source field missing in BIM → entry skipped + recorded;
                  if ≥ 1 NEEDS_DATA in a floor → floor verdict ≤ NEEDS_DATA.
```

---

## 10. Status Rules (the 5 verdicts, extended from Test Contract v2 §5.6.1)

```
VERDICT                MEANING                             WHEN
──────────────────────────────────────────────────────────────────────────
PASS_WITH_EVIDENCE     LOD 300 acceptance — engineer       all §5 MUSTs pass +
                       takeover-ready                       cross-artifact agrees +
                                                            artifact attached +
                                                            no skipped current test
──────────────────────────────────────────────────────────────────────────
LOD_200_ONLY           Drawn at design-development depth   meets Composition v2
                       (rooms, walls, basic dims) but       MUSTs but misses some
                       not yet construction-buildable       §5 MUSTs (e.g., DIMSTYLE
                                                            not locked, no scale bar)
──────────────────────────────────────────────────────────────────────────
PRELIMINARY            Drawn from heuristic/derived         source derived from brief
                       source; preview only                 defaults; some §5 MUSTs met
──────────────────────────────────────────────────────────────────────────
NEEDS_DATA             Cannot draw at this LOD without      source field missing
                       additional model/source data         (Opening / riser / roof
                                                            model absent)
──────────────────────────────────────────────────────────────────────────
FAIL_CONTRACT          Hard violation; CD red               wrong DIMSTYLE, fake dim
                                                            text, scale mismatch,
                                                            lineweight wrong, lineage
                                                            broken, hash mismatch
──────────────────────────────────────────────────────────────────────────

ROLL-UP:
   floor_verdict = worst region verdict on that floor.
   house_verdict = worst floor_verdict.
   (Conjunctive. One FAIL anywhere → house FAIL.)

POST-CD GATE (extends Test Contract v2 §5.11.2):
   CD passes only if house_verdict ∈ {PASS_WITH_EVIDENCE}
   OR explicitly accepted exception (dxf_accepted_exceptions.json).
   LOD_200_ONLY / PRELIMINARY / NEEDS_DATA on a CURRENT claim → CD red unless
   accepted with rationale.
```

---

## 11. Test Promotion Plan (local → golden → live)

```
TIER       WHERE                       PURPOSE
──────────────────────────────────────────────────────────────────────────
LOCAL      pytest on developer box     unit + semantic checks during dev
           (uses fixtures)
GOLDEN     CI golden suite             fixed fixture → expected artifact
           (golden_fast/golden_full)   byte-for-byte regression
LIVE       post-deploy CD              real deploy emits real ZIP; parser
                                       reads it; verdict.json drives gate

PROMOTION RULES:
   A check earns LOCAL when its assertion runs in a unit/integration test.
   A check earns GOLDEN when a fixture-based DXF is asserted bit-stable
      (regression net).
   A check earns LIVE when the post-deploy job parses a freshly generated
      house ZIP and the result lands in verdict.json.

A check is NOT considered "Phase 24 accepted" until it has earned LIVE.
Local-only ≠ acceptance; golden-only ≠ acceptance (Test Contract v2 §5.6.2).
```

---

## 12. Acceptance Matrix

| # | Requirement | Source doc | Source data required | Parser check | Live artifact | Status bar |
|---|---|---|---|---|---|---|
| 1 | AC1024 / mm | Composition v2 §2.5 | none | ezdxf doc.dxfversion + $INSUNITS | floor-N.dxf | MUST |
| 2 | Canonical layers | Composition v2 §3.1 | none | doc.layers list | floor-N.dxf | MUST |
| 3 | Audit XDATA per floor | Composition v2 §4.7 | export_id | xdata "SCAFFOLD" | floor-N.dxf | MUST |
| 4 | Manifest lineage | Test Contract v2 §5.9 | building_id | manifest.json + sha256 | manifest.json | MUST |
| 5 | Building ≠ Run id | Test Contract v2 §5.9 | building row | manifest comparison | manifest.json | MUST |
| 6 | Floor 1..N contiguous | Test Contract v2 §5.9 | floor rows | manifest floors[] | manifest.json | MUST |
| 7 | Scale viewport == label | THIS §5.1 | scale decision | viewport scale ratio | floor-N.dxf | MUST |
| 8 | Scale bar matches | THIS §5.8 | scale | scale bar bbox + label | floor-N.dxf | MUST |
| 9 | Dim count ≥ 4 (A1) | Detail Spec §3 | room geometry | count by layer | floor-N.dxf | MUST |
| 10 | Dim value within tol | THIS §5.2 + §9 | source map | dim.measurement vs map | dim_source_map.json | MUST |
| 11 | DIMSTYLE locked | THIS §5.5 | none | dim.dimstyle name | floor-N.dxf | MUST |
| 12 | Arrows OBLIQUE/CLOSEDFILLED | THIS §5.4 | none | DIMSTYLE DIMBLK | floor-N.dxf | MUST |
| 13 | Lineweight per layer | THIS §5.6 | none | doc.layers[*].lineweight | floor-N.dxf | MUST |
| 14 | Title block 10 fields | THIS §5.7 | spec + lineage | attrib/MTEXT readback | layout | MUST |
| 15 | source_status enum | Test Contract v2 §5.2.2 | discipline rows | manifest + title block | manifest.json | MUST |
| 16 | PDF↔DXF scale match | THIS §9 | none | pypdf vs ezdxf | floor-N.pdf + .dxf | MUST |
| 17 | PDF↔DXF dim agree | THIS §9 | source map | by dim_id key | both artifacts | MUST |
| 18 | No mojibake (PDF) | Detail Spec §1.4 | Thai font | pypdf text scan | floor-N.pdf | MUST |
| 19 | Mode 2 no stacking | Composition v2 §3.4 | floor bbox | bbox disjoint check | combined dxf | MUST |
| 20 | Verdict gate fail-closed | Test Contract v2 §5.11.2 | verdict.json | assert_verdict.js | verdict.json | MUST |
| 21 | A6 section markers | Detail Spec §4.6 | section model | layer A-ANNO scan | floor-N.dxf | MUST (when A6 emitted) |
| 22 | A7 roof geometry | Detail Spec §4.7 | roof model | A7 sheet entities | a7.dxf | MUST (when A7 emitted) |
| 23 | X3 setback compliance | Detail Spec §8.3 | site data | X3 dim + table | x3.dxf | MUST (when X3 emitted) |
| 24 | DIMSCALE per layout | THIS §5.5 | scale | layout DIMSCALE attr | layout | SHOULD |
| 25 | Visual gate clean | Visual Live Gate | UI testids | console+overflow+canvas | playwright artifacts | MUST (separate) |

(Cipher MUST implement parser checks for rows 1-23; row 25 already specified in Visual Live Gate doc.)

---

## 13. Cipher Implementation Handoff

```
Cipher MUST implement (no skips for current claims; Test Contract v2 §5.6.2):

FILES TO CREATE (paths illustrative — adjust to repo layout):

  src/backend/app/services/dxf/cad_quality.py
    - assert_cad_quality(dxf_path, manifest_floor) -> list[dict]    (§8.1)
    - _viewport_scale(vp), _scale_match(ratio, declared, tol)
    - _count_overall, _count_detail
    - _expected_lineweights() returning §5.6 table
    - _missing_title_block_fields(layout) checking §5.7 fields
    - _find_scale_bar / _scale_bar_geometry_matches_label

  src/backend/app/services/dxf/cross_artifact.py
    - assert_pdf_pair(pdf_path, dxf_quality_results) -> list[dict]   (§8.2)
    - load_dim_source_map(path) -> dict
    - cross_check(bim, dxf, pdf, source_map) -> list[dict]            (§9)

  src/backend/app/services/dxf/dim_source_map_emit.py
    - generate dim_source_map.json during DXF generation (§9 schema)
    - attach dim_id XDATA on each DIMENSION entity

  src/backend/app/services/dxf/emit_verdict.py
    - orchestrate: read ZIP → run assert_cad_quality per floor →
      run assert_pdf_pair → run cross_check → emit verdict.json (§8.3)
    - roll up floor → house verdict per §10

  src/backend/tests/dxf/test_cad_quality.py
    - one test per acceptance-matrix row 1-19 (§12)
    - all @pytest.mark.current (no skips)
    - fixtures: house_zip_fixture with VERIFIED source (LOD 300 happy path)
    - fixtures: house_zip_partial with NEEDS_DATA (verdict NEEDS_DATA expected)
    - fixtures: house_zip_faked (wrong dim text) → expects FAIL_CONTRACT

  scripts/verify/assert_verdict.js                                    (already in Test Contract v2 §5.11.2 — extend if needed)

  .github/workflows/post-deploy-live.yml
    - add job post-deploy-live-cad-quality: runs emit_verdict over real
      deployed pipeline output; gates on house_verdict == PASS_WITH_EVIDENCE
      (or accepted exception). needs: guard. The acceptance gate needs
      this job too.

DO NOT:
   - Add pytest.skip() on §12 rows 1-19 (current claims).
   - Mark a current artifact PASS_WITH_EVIDENCE without all §5 + §9 checks.
   - Treat derived/default source as "verified".
   - Re-implement helpers that exist (reuse Composition v2 + Test Contract v2).

DO:
   - Emit dim_source_map.json AT GENERATION TIME (not post-hoc) so the
     cross-check has ground truth.
   - Put DIMSTYLE creation in the CompositeAssembler bootstrap (§5.5).
   - Set layer lineweights at registration (§5.6).
   - Put 10 title block fields into a BLOCK with ATTDEF (§5.7) for robust parsing.
   - Tag every DIMENSION with XDATA dim_id for §9 cross-check.

ACCEPTANCE FOR HANDOFF:
   When all rows 1-19 verdicts are PASS_WITH_EVIDENCE on a real deploy with
   artifact attached, AND no current-claim tests are skipped, AND
   verdict.json shows house_verdict = PASS_WITH_EVIDENCE → Phase 24 closed
   for FLR-PLAN-DXF + manifest. Rows 21-23 (A6/A7/X3) follow when those
   generators land.
```

---

## 14. Open Questions / Decisions Needed

```
Q1 — DIMSTYLE annotative vs fixed-scale variants?
   Two valid approaches: (a) one DIMSTYLE with DIMSCALE=50 per layout,
   (b) annotative DIMSTYLE with multiple paper scales. AutoCAD supports both;
   ezdxf supports both. SCAFFOLD locks: fixed DIMSCALE per layout for MVP
   simplicity. Reconsider if engineers ask for multi-scale layouts.

Q2 — DIMBLK choice (OBLIQUE vs CLOSEDFILLED) on plans?
   Thai residential CD convention: tick (OBLIQUE) on plans, arrow on
   elevations/sections. Locked here unless engineer-of-record overrules.

Q3 — Title block: ATTRIB block vs MTEXT pattern?
   ATTRIB is more robust to parse but requires defining a BLOCK with ATTDEFs.
   SCAFFOLD locks: ATTRIB. Until block exists, MTEXT-pattern is acceptable
   FALLBACK with explicit pattern published here. Cipher decides per build cost.

Q4 — dim_source_map.json emitted as a manifest field or separate file?
   Separate file `dim_source_map.json` per floor recommended (independent of
   manifest). Decision: separate, listed in manifest.floors[].dim_source_map.

Q5 — Whether Mode 2 (single-file combined) is required for MVP?
   No. Mode 1 ZIP is default and sufficient for MVP. Mode 2 spec stays as the
   OPTIONAL ceiling. Cipher MAY defer Mode 2 implementation; the spec stands.

Q6 — Tolerance for dim measurement (the table in §5.2 says ±1 mm room,
   ±5 mm overall). Engineer-of-record may request tighter. Open for review.

Q7 — Existing tests with skip() on current claims (e.g.,
   `scratch/test_dxf_one_house_contract.py`): rename to @future with owner
   + unblock condition, OR remove the skips. Either is fine; mixing is not.
```

---

## Glossary

| Term | Meaning |
|---|---|
| **Phase 24 ceiling** | The LOD 300 acceptance bar this doc defines |
| **engineer-takeover-ready** | DXF an engineer can edit and sign, not "schematic preview" |
| **DIMSCALE** | DIMSTYLE global scale factor for fixed-scale layouts |
| **dim_id** | Shared key on BIM/DXF/PDF for cross-artifact matching (§9) |
| **dim_source_map.json** | Per-floor JSON joining source → expected → tolerance |
| **conjunctive gate** | One FAIL anywhere → whole fail (no "average") |
| **acceptance promotion** | Implemented surface → tested → live-gated (Test Contract v2 §5.6.2) |
| **takeover** | Engineer-of-record accepts the DXF and continues from it |
| **fixture-bit-stable** | Golden test: identical input → identical bytes (regression net) |
| **roll-up** | Region → floor → house, worst wins (§10) |

---

## Self-Audit (machine-checked — run from repo root)

```bash
# scripts/verify/audit_cad_quality_gate.sh
# Proves every required section exists. Cipher/CI runs this.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DOC="$ROOT/src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md"   # adjust to real path
[[ -f "$DOC" ]] || { echo "DOC not found: $DOC — fix path"; exit 2; }

required=(
"## 0. Completeness Contract"
"## 1. Status"
"## 2. Definitions"
"## 3. Existing Contract Summary"
"## 4. Gap Closure"
"## 5.1 Scale Proof"
"## 5.2 Dimension Correctness"
"## 5.3 Dimension Count"
"## 5.4 Arrowheads"
"## 5.5 DIMSTYLE Lock"
"## 5.6 Lineweight Convention"
"## 5.7 Title Block"
"## 5.8 Scale Bar"
"## 6. One-House Package"
"## 7. Document-Specific"
"## 8. Parser-Readable Acceptance"
"## 9. Cross-Artifact Consistency"
"## 10. Status Rules"
"## 11. Test Promotion Plan"
"## 12. Acceptance Matrix"
"## 13. Cipher Implementation Handoff"
"## 14. Open Questions"
"## Glossary"
)
miss=0
for h in "${required[@]}"; do
  grep -qF "$h" "$DOC" || { echo "MISSING: $h"; miss=$((miss+1)); }
done
echo "missing=$miss of ${#required[@]}"
[ "$miss" -eq 0 ] && echo "AUDIT PASS" || echo "AUDIT FAIL"
[ "$miss" -eq 0 ]
```

---

## Cross-References to Add to Prior Docs (Deliverable B)

```
Add the following sentence at the END of these existing docs (do NOT modify
their content otherwise):

(1) SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md — at the end of §5.11.2
    (the post-CD gate):

   "For full LOD 300 acceptance (Phase 24 ceiling), the post-CD gate also
    requires SCAFFOLD_CAD_QUALITY_GATE.md compliance:
    scale/dim correctness/DIMSTYLE/lineweight/title block/cross-artifact —
    not just lineage + manifest + 5-verdict roll-up."

(2) SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md — at the end of §3.5
    (title block vs viewport):

   "Title block FIELDS and parser-readable proof are specified in
    SCAFFOLD_CAD_QUALITY_GATE.md §5.7. Lineweight per layer is
    specified in CAD Quality Gate §5.6 (extends §3.1 of this doc)."

(3) SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md (Part 1) — at the end of §1.2
    (dimension string requirements):

   "Per-document MUST counts + dim value tolerance + DIMSTYLE / arrows /
    lineweight are locked in SCAFFOLD_CAD_QUALITY_GATE.md §5-§7."

These cross-refs are SUGGESTED edits to other docs. This doc itself does
not edit them.
```

---

## Phase 24 Planning Stub (Deliverable C — IF the folder exists)

```
If `.planning/phases/24-*/` exists and ROADMAP marks Phase 24 active:

.planning/phases/24-CAD-Quality/24-SPEC.md:
   - title: "Phase 24 — CAD Quality Gate"
   - scope: implement parser checks per
            SCAFFOLD_CAD_QUALITY_GATE.md §8 + §13.
   - deliverables: cad_quality.py, cross_artifact.py, emit_verdict.py,
                   dim_source_map_emit.py, tests, CD job.
   - exit criteria: §13 ACCEPTANCE FOR HANDOFF block.

.planning/phases/24-CAD-Quality/24-PLAN.md:
   - tasks list mirroring §13 file list, in dependency order:
     1. DIMSTYLE creation in Assembler (§5.5)
     2. Layer lineweight (§5.6) at registration
     3. Title block ATTRIB block (§5.7)
     4. dim_source_map emit at generation (§9)
     5. cad_quality.assert_cad_quality (§8.1)
     6. cross_artifact module (§9)
     7. emit_verdict orchestrator
     8. post-deploy-live-cad-quality job (§13)
     9. assert_verdict.js extension
     10. fixtures (LOD300 happy / NEEDS_DATA / FAIL)
   - estimated effort: not stated by this doc.

If the phase folder does NOT exist, do NOT create it from this doc. Wait for
ROADMAP/PROJECT to lock Phase 24 active.
```

---

## Final Output (the 6 items the brief requires)

### A. Changed Docs List

```
NEW:
  src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md       (this document)

CROSS-REFERENCES suggested (text-only, see "Cross-References to Add" above):
  src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md  (one sentence)
  src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md (one sentence)
  src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md             (one sentence)

PHASE 24 PLANNING (conditional, only if folder/roadmap supports):
  .planning/phases/24-CAD-Quality/24-SPEC.md  (stub spec, see above)
  .planning/phases/24-CAD-Quality/24-PLAN.md  (task list, see above)

NO existing doc is content-edited by this addendum.
```

### B. Summary of What Old Docs Had

```
Composition v2 + Test Contract v2 + Detail Spec already covered:
   one-house model, per-floor composite DXF, manifest + lineage,
   AC1024/mm/canonical layers, XDATA audit, LOD 200 vs 300 definitions,
   element count contract (dim ≥ 4), source_status enum, 5-verdict matrix,
   skip≠proof rule, verdict.json post-CD gate, multi-floor scope/arrangement,
   routing structure, fake geometry negative controls, package integrity.

Generator Impl Guide covered:
   honest tiering (CURRENT / PRODUCT-FIX / FUTURE), GeneratorInput contract,
   what's blocked by DB (Opening / device / roof models).

This was sufficient for PRODUCT SHAPE — but did not lock CAD drafting QUALITY.
```

### C. Summary of What Was Missing

```
1. Scale "1:50" was a text label only — no viewport ratio proof,
   no scale-bar geometry readback.
2. Dimension VALUE had no source-field map → expected mm → tolerance, so
   a wrong dim could be drawn without any test catching the wrong number.
3. DIMSTYLE was not locked (no name, no DIMTXT/DIMASZ/DIMEXO/DIMDEC values).
4. Arrowhead / tick style was not specified.
5. Lineweight per layer was missing from the layer table (color + linetype only).
6. Title block did not enumerate required fields nor a parser-readable proof
   (ATTRIB vs MTEXT pattern).
7. Cross-artifact consistency (BIM ↔ PDF ↔ DXF) had no shared key, no JSON
   schema, no algorithm.
8. Parser-readable acceptance JSON shape (the verdict.json checks list)
   was not standardized.
9. The status taxonomy lacked LOD_200_ONLY as a distinct verdict (collapsed
   into PRELIMINARY before, confusing engineers).
```

### D. New Acceptance-Quality Tables

```
- §5.5 DIMSTYLE Lock table (3 named styles, full attribute values)
- §5.6 Lineweight Convention table (lineweight column added to layer table)
- §5.7 Title Block Field table (10 locked fields with sources)
- §9 dim_source_map.json schema (per-floor source-of-truth join)
- §12 Acceptance Matrix (25 rows; per requirement: source, parser check,
       artifact, status bar)
- §8.3 verdict.json schema (the post-CD evidence shape)
```

### E. Exact Handoff Instructions for Cipher

```
(see §13 in this doc — file list, what to create, what NOT to do, acceptance
criteria. Cipher implements parser/validator/CD job exactly per §8.1, §8.2,
§9, §13. No skips on current claims (Test Contract v2 §5.6.2). DOC does not
edit code or evidence; Cipher does that next phase.)
```

### F. Final Status

```
DOC_READY_FOR_IMPLEMENTATION

Rationale:
  - All 14 required sections present (Self-Audit pass — see above).
  - MUST/SHOULD/MAY discipline used throughout.
  - No "implemented" claim made.
  - Parser-readable acceptance shape defined (§8.3 verdict.json schema).
  - Cross-artifact consistency joined by dim_id (§9).
  - Cipher handoff (§13) enumerates files + acceptance criteria.
  - Existing limitations (matrix surfaces, golden ≠ live) explicitly noted (§3 E).
  - Cross-references to prior docs are SUGGESTED text edits, not destructive.

If the implementer (Cipher) needs more source context (e.g., real
manifest.json from a current run, the actual exports.py mapper signature,
or current source_status emission), that's a NEEDS_MORE_SOURCE_CONTEXT
loop with Cipher — not a blocker for THIS document, which defines the bar.
```

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-22 | Omnia + นายท่าน | Initial Phase 24 CAD Quality Gate ceiling (scale/dim/DIMSTYLE/lineweight/title block/cross-artifact/parser evidence/5-verdict status/Cipher handoff) |

---

## End of CAD Quality Gate

```
The bar is set. Phase 24 ceiling locked:

   - Scale is PROVEN by viewport ratio + scale-bar geometry (not just text label).
   - Dimension correctness is JOINED to source via dim_id with mm tolerance.
   - DIMSTYLE / arrows / lineweight / title block are LOCKED, parser-readable.
   - Cross-artifact (BIM ↔ PDF ↔ DXF) agreement is REQUIRED, by shared key.
   - 5 verdicts distinguish LOD_200_ONLY / PRELIMINARY / NEEDS_DATA /
     PASS_WITH_EVIDENCE / FAIL_CONTRACT — no more "current/future" blur.
   - PASS_WITH_EVIDENCE = engineer-takeover-ready, not "opens fine".

This document does not claim implementation. Cipher implements per §13.
The status of any artifact remains PRELIMINARY until §8 + §9 parser
checks land green in post-deploy CD with verdict.json showing
PASS_WITH_EVIDENCE.

A wrong drawing with the right label is still a wrong drawing.
This contract is the line where that stops being accepted.
```

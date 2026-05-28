# SCAFFOLD — CAD Quality Gate HARDENING PASS

**Document:** `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md`
**Created:** 2026-05-22
**Status:** LOCKED v1.0 — extension of `SCAFFOLD_CAD_QUALITY_GATE.md` (Phase 24 ceiling)
**Current repo location:** `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md`.
If promoted into `src/docs/testing/`, update cross-references once; do not keep
two divergent copies.
**Audience:** Cipher (implementer), reviewer, engineer-of-record, CD
**Scope:** Closes the 10 gaps identified after the initial CAD Quality Gate ceiling:
            (1) one-house combined discipline contract, (2) expanded layer/lineweight table,
            (3) Electrical proof depth, (4) Sanitary proof depth, (5) Civil/Structural proof,
            (6) DIMSCALE wording lock, (7) title block X-TBLK lock, (8) dim_source_map location,
            (9) implementation reality matrix, (10) cross-reference snippets.
**Does NOT replace** `SCAFFOLD_CAD_QUALITY_GATE.md`. Reads as Part B of that document.
**Does NOT edit code** or test evidence. Documentation-only hardening.

---

## 0. Completeness Contract (read first — audited at the end)

```
This hardening pass adds 10 LOCKED items to the CAD Quality Gate ceiling.
Self-Audit (§ end) proves each. No "implemented" claim is made; this is the
acceptance bar Cipher implements against.

REQUIRED SECTIONS:
  [ ] 1  One-House Combined CAD Discipline Contract
  [ ] 2  Expanded Layer + Lineweight Table (canonical + legacy aliases)
  [ ] 3  Electrical Proof — depth requirements
  [ ] 4  Sanitary Proof — depth requirements
  [ ] 5  Civil / Structural Proof — depth requirements
  [ ] 6  DIMSCALE Wording Lock
  [ ] 7  Title Block — X-TBLK canonical lock
  [ ] 8  dim_source_map — package location + manifest field
  [ ] 9  Current Implementation Reality Matrix
  [ ] 10 Cross-Reference Snippets (for 3 prior docs)
  [ ] 11 Updated Acceptance Matrix Rows
  [ ] 12 Glossary Updates
  [ ] Completeness Contract (this box)
  [ ] Self-Audit (machine-checked)

WORDING DISCIPLINE (carried forward from Quality Gate):
   MUST   = blocks acceptance (CD red on violation)
   SHOULD = recommended; non-blocking but reviewed
   MAY    = optional display preference
   "implemented" appears only with cited code/test evidence (see §9 reality matrix).
   Code-evidence vs contract-required is explicit in §9; we never conflate them.

CONTEXT (from cross-check of existing code/docs):
   - Layer mismatch between docs (E-LITE / E-POWR / S-PIPE-CW…) and code
     (E-LIGHT / E-POWER / S-PIPE). The contract MUST pick canonical names;
     legacy aliases SHOULD be migration-noted, not accepted at gate.
   - No Civil layers in any prior doc table.
   - drawing_conventions.py LayerSpec has name/color/linetype only — no lineweight.
   - dxf_generator.py title block is A-TITLE with 6 text lines — not X-TBLK ATTRIB.
   - exports.py maps site_boundary / roof / footings into DXFCompositionInput but
     the DXF does not yet draw them.
   These are the realities §9 documents; this doc does not "implement" them.
```

---

# 1. One-House Combined CAD Discipline Contract

```
The question this section answers (explicitly):

  "Is FLR-PLAN-DXF a per-floor COMPOSITE CAD file containing
   A + E + S + C + X overlays? OR is it Architecture-only with E/S/C
   sitting in separate files?"

DECISION (locked, matching Composition v2 §1.0 + §3.4):

   FLR-PLAN-DXF (per floor) IS a COMBINED CAD file containing ALL applicable
   disciplines as overlays on ONE modelspace, separated by layer prefix.

   Discipline prefixes on a single floor DXF:
      A-*  Architecture (always present)
      E-*  Electrical    (present if Electrical source available)
      S-*  Sanitary      (present if Sanitary source available)
      C-*  Civil/Struct  (present if Civil source available — new in this hardening)
      X-*  Shared sheet  (title block, north, scale bar — always present)

MINIMUM REQUIRED LAYERS / ENTITIES PER DISCIPLINE (LOD 300 ceiling):

   ARCHITECTURE (always — even if A is the only discipline):
   MUST  A-WALL (walls), A-ROOM (room polygons + labels), A-DIMS (dimensions),
         A-ANNO (notes/legend), A-GRID (column grid if Civil present)
   MUST  walls form closed loops; rooms do not overlap; dims ≥ 4 (Detail Spec §3)

   ELECTRICAL (if source provides device + route data):
   MUST  E-LIGHT, E-POWER, E-CIRC, E-PANEL, E-TEXT (see §3 for entity-level MUSTs)
   PRELIMINARY: if only counts (no positions/routes) — drawn schematic with
                NEEDS_DATA marker; cannot claim VERIFIED on E-* (Quality Gate §5.2)

   SANITARY (if source provides pipe + fixture data):
   MUST  S-PIPE, S-FIXT, S-VENT, S-TEXT (see §4)
   PRELIMINARY: if only fixtures (no routes) — schematic only

   CIVIL/STRUCTURAL (if source provides structural data):
   MUST  C-GRID, C-COL, C-FOOT, C-BEAM, C-DIMS, C-TEXT (see §5)
   NEW IN THIS HARDENING — previously not in any layer table.

   SITE / ROOF (X3 / A7 sheets — separate DXFs OR overlays):
   These remain as their own document codes (A7, X3) per Detail Spec.
   They are NOT typically overlaid on FLR-PLAN-DXF (different scales, different
   sheets). FLR-PLAN-DXF contains the FLOOR view; site is its own.

MISSING SOURCE DATA RULE (extends Quality Gate §5.2):

   If a discipline's source data is absent:
   MUST  emit a NEEDS_DATA marker (text annotation on A-ANNO) naming the
         missing source
   MUST  set manifest.floors[].source_status_by_discipline accordingly
   MUST NOT draw fake geometry to fill the gap (R5 — Implementation Guide)
   MUST NOT claim source_status="verified" for that discipline at gate

CIPHER NOTE:
   The DXFCompositionInput already maps site_boundary, roof, footings (per
   exports.py per the review). Those are typically NOT drawn on FLR-PLAN-DXF
   — they belong to X3 / A7 / C4 sheets respectively. Cipher MUST route them
   to their own sheets, NOT into FLR-PLAN-DXF, to avoid scale/overlay confusion.
```

---

# 2. Expanded Layer + Lineweight Table (canonical lock + legacy aliases)

```
This SUPERSEDES the layer tables in:
   - SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md §3.1
   - SCAFFOLD_CAD_QUALITY_GATE.md §5.6
for purposes of Phase 24 acceptance.

CANONICAL NAMES are the only names a passing layer registration may use.
LEGACY ALIASES are documented for migration; the gate FAILs on legacy names.

Layer name           Color  Linetype     Lineweight    Discipline   Element
─────────────────────────────────────────────────────────────────────────────────
ARCHITECTURE (A-*) — extended from Composition v2 §3.1
A-WALL               7      CONTINUOUS   50  (0.50mm)  Arch         walls (heaviest)
A-WALL-HATCH         7      hatch        (n/a fill)    Arch         wall poché
A-DOOR               4      CONTINUOUS   25  (0.25mm)  Arch         doors + swing
A-WIND               5      CONTINUOUS   25  (0.25mm)  Arch         windows
A-ROOM               3      CONTINUOUS   18  (0.18mm)  Arch         room labels/area
A-DIMS               3      CONTINUOUS   13  (0.13mm)  Arch         dimensions
A-FIXT               6      CONTINUOUS   18  (0.18mm)  Arch         fixtures (WC/sink)
A-ANNO               7      CONTINUOUS   13  (0.13mm)  Arch         notes/legend/NEEDS_DATA
A-GRID               4      CENTER       13  (0.13mm)  Arch         structural grid bubbles

ELECTRICAL (E-*) — RESOLVED naming clash
E-LIGHT              2      CONTINUOUS   25  (0.25mm)  Elec         light fixtures
   ↑ canonical (matches code per review).  LEGACY alias: E-LITE (deprecated).
E-POWER              5      CONTINUOUS   25  (0.25mm)  Elec         receptacles
   ↑ canonical.  LEGACY alias: E-POWR (deprecated).
E-CIRC               1      DASHED       18  (0.18mm)  Elec         circuit / home-run lines
E-PANEL              2      CONTINUOUS   25  (0.25mm)  Elec         panelboard symbol
E-TEXT               2      CONTINUOUS   13  (0.13mm)  Elec         electrical text/labels
E-DIMS               2      CONTINUOUS   13  (0.13mm)  Elec         electrical dims (rare)

SANITARY (S-*) — REPLACED prior S-PIPE-CW/DR/VT split with single-layer convention
S-PIPE               5      CONTINUOUS   35  (0.35mm)  San          all pipe runs
   ↑ canonical (matches code).  Differentiation is by ENTITY ATTRIBUTE
   (pipe_type ∈ {CW, HW, DR, VT}), NOT by separate layer. See §4 for
   parser proof. LEGACY aliases: S-PIPE-CW / S-PIPE-DR / S-PIPE-VT
   (deprecated; cause FAIL if used at gate).
S-FIXT               6      CONTINUOUS   18  (0.18mm)  San          plumbing fixtures
S-VENT               4      DASHED2      25  (0.25mm)  San          vent stacks / risers
S-TEXT               6      CONTINUOUS   13  (0.13mm)  San          pipe labels (Ø, slope)

CIVIL / STRUCTURAL (C-*) — NEW (was missing from all prior tables)
C-GRID               4      CENTER       18  (0.18mm)  Civil        structural grid lines
C-COL                7      CONTINUOUS   50  (0.50mm)  Civil        columns (heavy like walls)
C-FOOT               7      HIDDEN       35  (0.35mm)  Civil        footings (below grade)
C-BEAM               7      HIDDEN       35  (0.35mm)  Civil        beams (overhead, hidden in plan)
C-REBAR              1      CONTINUOUS   25  (0.25mm)  Civil        rebar callouts (in details)
C-DIMS               3      CONTINUOUS   13  (0.13mm)  Civil        structural dims
C-TEXT               7      CONTINUOUS   13  (0.13mm)  Civil        column/footing/beam ids

SHARED / SHEET (X-*)
X-TBLK               7      CONTINUOUS   35  (0.35mm)  Shared       title block frame + ATTRIB
X-NORT               7      CONTINUOUS   25  (0.25mm)  Shared       north arrow
X-SCBAR              7      CONTINUOUS   25  (0.25mm)  Shared       scale bar (NEW — was on X-TBLK)

NON-PLOT
DEFPOINTS            7      CONTINUOUS   0   (no plot) Shared       audit XDATA marker points

LINEWEIGHT HIERARCHY (visual readability rule — extends Quality Gate §5.6):
   A-WALL = C-COL (0.50)            heaviest — primary structure visible
   > C-FOOT = C-BEAM = X-TBLK = S-PIPE (0.35)   secondary structure / framing
   > A-DOOR = A-WIND = E-LIGHT = E-POWER = E-PANEL = C-REBAR = X-NORT = X-SCBAR
                                     = S-VENT (0.25)              medium
   > A-ROOM = A-FIXT = S-FIXT = C-GRID = E-CIRC (0.18)            light
   > A-DIMS = A-ANNO = C-DIMS = C-TEXT = E-TEXT = E-DIMS
       = S-TEXT (0.13)               lightest visible (text + dims)

   RULE (extends Quality Gate §5.6): walls MUST be heavier than dimensions;
   structural columns MUST equal walls (both 0.50); pipes MUST be heavier than
   electrical (0.35 > 0.25) for plumbing clarity.

LEGACY ALIAS POLICY:
   MUST   the layer registry uses ONLY canonical names from this table.
   MUST   if a legacy alias appears in the DXF → FAIL_CONTRACT.
   SHOULD migration helper (in code) maps legacy → canonical at write time
          (one-time, with a deprecation warning logged).
   MAY    older fixture-based golden tests reference legacy names; they
          MUST be regenerated, not exempted.

PARSER PROOF (extends Quality Gate §8.1):
   - assert every layer name in doc.layers ∈ canonical set above
   - assert no legacy alias present (FAIL otherwise)
   - assert each canonical layer's lineweight matches table within ±1 (DXF unit hundredths-of-mm)
```

---

# 3. Electrical Proof — depth requirements (G3 feedback)

```
Previous bar (Quality Gate §5.6 + Composition v2 §4.3) said "E-* layers must
exist + routes have typed vertices." That is layer-level proof — not enough.
Phase 24 requires CODE-LEVEL proof per electrical entity.

REQUIRED ELECTRICAL ENTITY ATTRIBUTES (each device + circuit entity):

A. Every device (light fixture / receptacle) entity MUST carry XDATA:
   appid = "SCAFFOLD"
   {
     "kind": "light" | "receptacle" | "switch" | "panel",
     "device_id": "L-101" / "R-203" / "SW-104" / "PNL-1",
     "circuit_id": "CCT-01",            # the circuit it belongs to
     "panel_ref": "PNL-1",              # which panel feeds it
     "load_w": 60,                       # individual load in watts (optional for switch)
     "source_status": "verified" | "preliminary" | "needs_data"
   }

B. Every CIRCUIT entity (polyline on E-CIRC layer) MUST carry XDATA:
   {
     "kind": "circuit",
     "circuit_id": "CCT-01",
     "panel_ref": "PNL-1",
     "circuit_type": "lighting" | "receptacle" | "dedicated",
     "wire_size_mm2": 2.5,
     "breaker_a": 16,
     "phase": "L1" | "L2" | "L3" | "1P",   # 3φ assignment per E2 doc
     "is_home_run": false,                  # true on the segment back to panel
     "source_status": "verified" | "preliminary"
   }

C. Circuit polylines MUST have typed vertices (Composition v2 §4.3):
   vertex.kind ∈ {waypoint, turn, junction, home_run, riser_up, riser_down}
   Bare polyline (untyped vertices) on E-CIRC → FAIL_CONTRACT.

D. Visible LABELS on E-TEXT (parser reads via regex on text near entity):
   MUST  circuit_id label near each circuit origin (e.g., "CCT-01")
   MUST  wire size label near each circuit segment (e.g., "2.5 mm²")
   MUST  breaker label on panel schedule reference (e.g., "16A")
   SHOULD load wattage label at each fixture cluster (e.g., "3×60W")

E. Panel symbol on E-PANEL MUST:
   MUST  carry XDATA panel_ref + connected_kw + main_breaker_a
   MUST  be referenced by ≥ 1 circuit's panel_ref XDATA

PARSER PROOF JSON (Cipher emits, gate reads):

  electrical_proof_floor-{N}.json:
  {
    "schema": "scaffold.electrical_proof/1",
    "floor_number": 1,
    "panels": [{"panel_ref": "PNL-1", "main_a": 100, "connected_kw": 8.5}],
    "circuits": [
      {"circuit_id": "CCT-01", "panel_ref": "PNL-1",
       "type": "lighting", "wire": 2.5, "breaker_a": 16, "phase": "1P",
       "vertex_kinds": ["home_run","waypoint","turn","junction"],
       "device_count": 4, "source_status": "verified"}
    ],
    "devices_total": 18,
    "orphans": []   # devices with no resolvable circuit_id → MUST be 0 for PASS
  }

STATUS BAR (per Quality Gate §10):
   PASS_WITH_EVIDENCE  : sections A-E all present, parser proof clean,
                         electrical_proof JSON emitted, source_status="verified"
   PRELIMINARY         : devices/circuits drawn from heuristic (e.g., 1 light
                         per room rule) but no actual placement source
   NEEDS_DATA          : no device positions in source — only counts/totals;
                         E-* layers either empty OR marked schematic + NEEDS_DATA
   FAIL_CONTRACT       : orphan devices, missing XDATA, bare polyline on E-CIRC,
                         circuit_id not matching panel, label/XDATA mismatch
```

---

# 4. Sanitary Proof — depth requirements (G4 feedback)

```
Previous bar said "S-PIPE-* layers + slope text on a layer." That is not
parser-readable proof of plumbing correctness.

REQUIRED SANITARY ENTITY ATTRIBUTES:

A. Every pipe RUN (polyline on S-PIPE) MUST carry XDATA:
   {
     "kind": "pipe",
     "route_id": "CW-01" | "HW-02" | "DR-01" | "VT-01",
     "pipe_type": "CW" | "HW" | "DR" | "VT",     # cold/hot/drain/vent
     "diameter_in": 0.5 | 0.75 | 1 | 2 | 3 | 4,   # standard sizes
     "slope_ratio": "1:100",                       # drainage only ("" for supply)
     "material": "PPR" | "PVC",
     "source_status": "verified" | "preliminary"
   }

B. Pipe vertices MUST be typed (same convention as Electrical):
   {waypoint, turn, junction, cleanout, riser_up, riser_down}
   Drainage MUST include cleanout vertices per code (every 15m or direction change).
   Direction-change without a typed vertex → FAIL_CONTRACT.

C. Pipe direction arrow (for drainage):
   MUST  every DR route segment includes a flow-direction arrow (block insert
         "ARROW" or LWPOLYLINE arrow) pointing downstream.
   MUST  vent (VT) runs do not require flow arrows.

D. Visible LABELS on S-TEXT:
   MUST  diameter label near each pipe segment (e.g., "Ø 1/2"" or "Ø 13 mm")
   MUST  slope label on each drainage run (e.g., "↘ 1:100")
   SHOULD route_id label near origin (e.g., "CW-01")

E. Fixture connection proof (when fixture source exists):
   MUST  every S-FIXT fixture entity carries XDATA:
         {fixture_id, fixture_type (WC/LAV/SHWR/SINK), wsfu, dfu,
          connected_routes:[route_id,...]}
   MUST  for each fixture, its connected_routes IDs MUST resolve to actual
         S-PIPE entities ending within tolerance (50mm) of the fixture point.
   MUST  no fixture without at least one supply (CW) and one drain (DR)
         connection → orphan fixture = FAIL_CONTRACT.

F. Vent / riser symbol:
   MUST  every S-VENT entity ends with a vent-through-roof symbol OR a
         riser_up vertex (multi-floor connection per Composition v2 §4.7).

PARSER PROOF JSON:

  sanitary_proof_floor-{N}.json:
  {
    "schema": "scaffold.sanitary_proof/1",
    "floor_number": 1,
    "routes": [
      {"route_id": "CW-01", "type": "CW", "diameter_in": 0.5,
       "vertex_kinds": ["waypoint","turn","junction"], "label_ok": true,
       "source_status": "verified"},
      {"route_id": "DR-01", "type": "DR", "diameter_in": 4,
       "slope": "1:100", "cleanouts": 2, "vertex_kinds": [...],
       "label_ok": true, "source_status": "verified"}
    ],
    "fixtures": [
      {"fixture_id": "WC-01", "type": "WC", "wsfu": 5, "dfu": 4,
       "connected": ["CW-01","DR-01"], "ok": true}
    ],
    "orphans": []     # fixtures without supply+drain → MUST be 0 for PASS
  }

STATUS BAR:
   PASS_WITH_EVIDENCE  : A-F all met, JSON emitted, orphans=0,
                         every fixture supply+drain connected
   PRELIMINARY         : pipes drawn schematic (not actual route); fixtures
                         exist but only logical connections (no geometric tail)
   NEEDS_DATA          : no pipe route source — only WSFU/DFU totals;
                         S-PIPE either empty OR schematic + NEEDS_DATA marker
   FAIL_CONTRACT       : orphan fixture, untyped vertex, missing diameter
                         label, missing slope on drainage, riser misalignment
                         (Composition v2 §4.6)
```

---

# 5. Civil / Structural Proof — depth requirements (G5 feedback)

```
COMPLETELY NEW — no Civil layers/proof existed in any prior table.

REQUIRED CIVIL ENTITY ATTRIBUTES:

A. Structural grid (C-GRID):
   MUST  grid lines drawn as LWPOLYLINE on C-GRID, linetype CENTER
   MUST  grid intersections marked with bubble blocks carrying ATTRIB:
         {grid_id: "A" | "B" | ... (X axis) | "1" | "2" | ... (Y axis)}
   MUST  grid forms an orthogonal pattern (matches column positions)

B. Columns (C-COL):
   Every column entity (CIRCLE / closed POLYLINE / BLOCK insert) MUST carry XDATA:
   {
     "kind": "column",
     "column_id": "C1" | "C2" | ... ,            # unique
     "grid_ref": "A-1" | "B-2" | ...,             # which grid intersection
     "section": "200x200" | "Ø250" | ...,          # column section
     "fc_ksc": 240,                                # concrete grade
     "rebar_summary": "4-DB16+DB10@200",            # main + stirrups summary
     "source_status": "verified" | "preliminary"
   }

C. Footings (C-FOOT, drawn dashed because below grade):
   Every footing MUST carry XDATA:
   {
     "kind": "footing",
     "footing_id": "F1" | "F2" | ...,
     "column_ref": "C1",                           # which column it supports
     "size_mm": "1500x1500x300",                    # WxLxD
     "soil_bearing_tsm": 8,                         # assumed bearing
     "source_status": "verified" | "preliminary"
   }
   MUST  every column's footing_ref exists; every footing's column_ref exists
         (1:1 unless multi-column footing — then column_refs[] list).
   MUST  footing dimensions LABELED on C-TEXT next to entity.

D. Beams (C-BEAM, drawn HIDDEN linetype because overhead/below ceiling):
   Each beam MUST carry XDATA:
   {
     "kind": "beam",
     "beam_id": "B1" | "B2" | ...,
     "span_ref": ["C1", "C2"],                      # start/end columns
     "section": "200x400",                           # WxD
     "rebar_summary": "4DB16-top + 2DB12-bot, RB6@200",
     "source_status": "verified" | "preliminary"
   }
   MUST  every beam's span_ref columns exist in C-COL.
   SHOULD beam ids labeled on C-TEXT mid-span.

E. Structural dimensions (C-DIMS):
   MUST  use DIMSTYLE SCAFFOLD-DIM-PLAN (Quality Gate §5.5)
   MUST  grid-to-grid dimensions across the structural grid
   MUST  footing size dimensions where shown
   SHOULD column-section size annotation

F. Cross-reference to source data:
   Civil source (per Detail Spec C1/C2/C3/C4 + Generator Impl Guide) is the
   civil calculator output: civil.beams[], civil.columns[], civil.slabs[],
   civil.footing[].
   MUST  every C-* entity's id resolves to a row in civil.{beams|columns|slabs|footing}
   MUST  if civil calculator did NOT emit member design (per Impl Guide §5.1
         current state) → C-COL/C-FOOT/C-BEAM either absent OR marked
         NEEDS_DATA. Drawing fake beam positions while calc lacks them = FAIL.

PARSER PROOF JSON:

  civil_proof_floor-{N}.json:
  {
    "schema": "scaffold.civil_proof/1",
    "floor_number": 1,
    "grid": {"x_axes": ["A","B","C"], "y_axes": ["1","2","3"]},
    "columns": [
      {"column_id": "C1", "grid_ref": "A-1", "section": "200x200",
       "rebar": "4DB16+DB10@200", "source_status": "verified"}
    ],
    "footings": [
      {"footing_id": "F1", "column_ref": "C1", "size": "1500x1500x300",
       "source_status": "verified"}
    ],
    "beams": [
      {"beam_id": "B1", "span_ref": ["C1","C2"], "section": "200x400",
       "source_status": "verified"}
    ],
    "orphans": []    # any entity whose id doesn't resolve to source row
  }

STATUS BAR:
   PASS_WITH_EVIDENCE  : grid + columns + footings + beams present with full
                         XDATA, every id resolves to civil.* source row,
                         dimensions present, JSON emitted
   PRELIMINARY         : grid + column positions only, derived from room
                         spans (no civil member design yet — typical current
                         state per Impl Guide §5.1)
   NEEDS_DATA          : no civil calculator emission for members; C-* either
                         omitted OR marked NEEDS_DATA (note on A-ANNO)
   FAIL_CONTRACT       : orphan column (no footing), orphan footing (no
                         column), beam without span columns, faked dimensions,
                         missing required XDATA, wrong layer

CIPHER NOTE:
   exports.py maps "footings" into DXFCompositionInput per the review.
   Cipher MUST route those into C-FOOT entities ON THE FOUNDATION SHEET (C4)
   rather than (or in addition to) FLR-PLAN-DXF, per §1 (site/foundation are
   typically their own sheets). Footing PLAN view = C4 = a separate DXF.
```

---

# 6. DIMSCALE Wording Lock (G6 feedback)

```
THE AMBIGUITY (Quality Gate §5.5 lines 342-343):
   "values in MODELSPACE mm — at 1:50 paperspace, DIMTXT 2.5 → 0.05mm on paper,
    so use DIMSCALE = 50 in the layout-scaled DIMSTYLE, OR use annotation-scale."
   ← the "OR" was open. Implementers can interpret differently.

LOCKED FOR MVP (replaces the OR):

   SCAFFOLD MVP uses FIXED-SCALE DIMSTYLE per layout.
   Annotative DIMSTYLE is NOT used in MVP. (Reconsider in Phase 25 if needed.)

EXACT VALUES (this REPLACES Quality Gate §5.5 table values where they conflict):

   All DIMSTYLE attribute values below are MODEL-INTENDED. They render at
   PAPERSPACE size = MODEL_VALUE / DIMSCALE.

   DIMSTYLE name           DIMSCALE  DIMTXT  DIMASZ  DIMEXO  DIMEXE  DIMDEC  DIMBLK
   ─────────────────────────────────────────────────────────────────────────────────
   SCAFFOLD-DIM-PLAN-1-50    50      125     125     31.25   62.5    0       OBLIQUE
   SCAFFOLD-DIM-PLAN-1-100   100     250     250     62.5    125     0       OBLIQUE
   SCAFFOLD-DIM-ELEV-1-50    50      125     150     31.25   62.5    0       CLOSEDFILLED
   SCAFFOLD-DIM-ELEV-1-100   100     250     300     62.5    125     0       CLOSEDFILLED
   SCAFFOLD-DIM-DETAIL-1-20  20       36      36     10      20      0       OBLIQUE

   Paper-equivalent (after DIMSCALE division):
      DIMTXT 125 / 50 = 2.5mm on paper at 1:50 ✓
      DIMTXT 250 / 100 = 2.5mm on paper at 1:100 ✓
      DIMASZ 125 / 50 = 2.5mm on paper at 1:50 ✓
      DIMTXT 36 / 20 = 1.8mm on paper at 1:20 (detail) ✓

   ALL OTHER DIMSTYLE ATTRIBUTES (carry forward from Quality Gate §5.5):
      DIMTAD = 1, DIMLUNIT = 2, DIMZIN = 8, DIMSE1 = 0, DIMSE2 = 0
      DIMTXSTY = "SARABUN-CAD" (or fallback supporting Thai labels)
      DIMCLRD = 256, DIMCLRE = 256, DIMCLRT = 256 (BYLAYER from A-DIMS/C-DIMS)

WHY FIXED-SCALE FOR MVP:
   1. Simpler to implement and parse (one DIMSTYLE per viewport scale)
   2. Avoids the annotative-scale list maintenance complexity
   3. Engineers can re-style if they switch to annotative in their own DWG
   4. ezdxf fixed-DIMSCALE round-trip is well-tested

LAYOUT-TO-DIMSTYLE ASSIGNMENT RULE:
   MUST  each paperspace layout declares its scale (in title block "scale" field)
   MUST  every DIMENSION on that layout's viewports uses the matching DIMSTYLE
         (e.g., layout "FLOOR-1 1:50" → all dims use SCAFFOLD-DIM-PLAN-1-50)
   FAIL_CONTRACT if layout scale and DIMSTYLE mismatch (e.g., 1:100 layout
   with DIMSTYLE-PLAN-1-50 dims).

PARSER PROOF (extends Quality Gate §8.1):
   for layout in paperspace_layouts:
       scale = layout.title_block["scale"]   # e.g., "1:50"
       expected_dimstyle_prefix = f"SCAFFOLD-DIM-PLAN-{scale.replace(':','-')}"
       for dim in viewport.dimensions:
           assert dim.dxf.dimstyle.startswith(expected_dimstyle_prefix) \
               or dim.dxf.dimstyle == f"SCAFFOLD-DIM-ELEV-{scale.replace(':','-')}"
```

---

# 7. Title Block — X-TBLK Canonical Lock (G7 feedback)

```
THE CLASH:
   - Quality Gate §5.7 specified X-TBLK on its own layer with ATTRIB.
   - Current code (per review): dxf_generator.py line ~776 uses A-TITLE
     with 6 plain text lines (MTEXT) — not ATTRIB, not X-TBLK.
   This conflict MUST be resolved at the contract level so Cipher migrates
   the code to the canonical surface.

LOCKED DECISIONS:

   CANONICAL LAYER:  X-TBLK
   LEGACY ALIAS:     A-TITLE (deprecated; produces FAIL_CONTRACT at gate)

   CANONICAL CONTENT:  one BLOCK named "SCAFFOLD-TITLEBLOCK" containing
                      ATTDEFs for the 10 fields (Quality Gate §5.7).
                      Inserted into every paperspace layout as a BLOCK
                      REFERENCE with ATTRIB tag/value pairs.

   FALLBACK (TRANSITIONAL — only during migration):
                      MTEXT entries with predictable pattern lines:
                        "Project Code: <value>"
                        "Sheet: <value>"
                        ...etc.
                      Parser MAY accept this FALLBACK for one (1) release
                      cycle while Cipher migrates. After the cycle, ATTRIB
                      is the ONLY accepted form.

REQUIRED ATTDEF TAGS (10 — exact tag names locked):

   Tag                    Value (example)
   ─────────────────────────────────────────────────────────────
   PROJECT_CODE           "PRJ-2026-001"
   PROJECT_NAME           "Bann Suk 2-Storey"
   SHEET_NUMBER           "A1-01"
   DRAWING_TITLE          "FLOOR PLAN - LEVEL 1"
   SCALE                  "1:50"
   DATE                   "2026-05-22"
   AUDIT_TAG              "SCAFFOLD-RUN:<proj>:v<v>:run<r>:exp<e>"
   DESIGN_RUN_ID          "<uuid>"
   EXPORT_ID              "<uuid>"
   SOURCE_STATUS          "verified" | "preliminary" | "needs_data"
   LOD_STATUS             "LOD 200" | "LOD 300"

   (10 acceptance fields per Quality Gate §5.7. LOD_STATUS counts toward the
   field-count requirement.)

REQUIRED LAYOUT:

   MUST  the title block block reference lives on layer X-TBLK in PAPERSPACE
   MUST  every paperspace layout (FLOOR-1, FLOOR-2, FLOOR-3, COMPOSITE if
         present per Composition v2 §4.2) has its own title block instance
   MUST  none of the 10 ATTRIB values is empty (empty value → FAIL_CONTRACT)
   MUST  AUDIT_TAG matches Canonical §1.5 regex; mismatch → FAIL_CONTRACT
   MUST  SOURCE_STATUS = one of the enum values (Test Contract v2 §5.2.2)
   MUST  the title block frame geometry on X-TBLK uses lineweight 0.35 (§2)

PARSER PROOF (extends Quality Gate §8.1):
   for layout in paperspace_layouts:
       tb = layout.query("INSERT[name=='SCAFFOLD-TITLEBLOCK']").first
       assert tb is not None, "missing title block insert"
       attribs = {a.dxf.tag: a.dxf.text for a in tb.attribs}
       for required in REQUIRED_TAGS:
           assert required in attribs and attribs[required].strip(), \
               f"title block missing/empty: {required}"
       # AUDIT_TAG regex check
       assert re.match(AUDIT_REGEX, attribs["AUDIT_TAG"])
       # SOURCE_STATUS enum check
       assert attribs["SOURCE_STATUS"] in {"verified","preliminary","needs_data"}

CIPHER MIGRATION TASKS:
   1. Create BLOCK "SCAFFOLD-TITLEBLOCK" with 10 ATTDEFs (Assembler bootstrap).
   2. Replace dxf_generator.py title block writer (line ~776) to insert the
      block on layer X-TBLK with attribs filled.
   3. Remove A-TITLE layer creation (or keep it empty/non-plot during one
      transition release).
   4. Update any test that asserts A-TITLE to assert X-TBLK ATTRIB tags.
   5. Add deprecation log when A-TITLE entities are encountered.
```

---

# 8. dim_source_map — Package Location + Manifest Field (G8 feedback)

```
THE GAP (Quality Gate §9 said "one per floor, attached to the export" — vague):
   - WHERE in the ZIP?
   - HOW does the manifest reference it?
   - WHAT happens to dimensions without dim_id?

LOCKED LOCATION + REFERENCE:

   ZIP STRUCTURE (extends Test Contract v2 §5.1.1):
      dxf/
        floor-1.dxf
        floor-2.dxf
      proofs/                              # NEW directory for proof JSONs
        dim_source_map_floor-1.json
        dim_source_map_floor-2.json
        electrical_proof_floor-1.json     (per §3)
        electrical_proof_floor-2.json
        sanitary_proof_floor-1.json       (per §4)
        sanitary_proof_floor-2.json
        civil_proof_floor-1.json          (per §5)
        civil_proof_floor-2.json
      manifest.json
      verdict.json                         (per Test Contract v2 §5.11)

   MANIFEST EXTENSION (extends Test Contract v2 §5.1.1):

   {
     "schema": "scaffold.dxf.manifest/2",
     "project_id": "<uuid>",
     ...
     "floor_count": 2,
     "floors": [
       {
         "floor_number": 1,
         "floor_id": "<uuid>",
         "level_z_mm": 0,
         "floor_to_floor_height_mm": 3000,
         "dxf_file": "dxf/floor-1.dxf",
         "sha256": "<dxf hash>",
         "source_status": "verified",
         "source_status_by_discipline": {       # NEW (per §1 missing-data rule)
           "architecture": "verified",
           "electrical": "verified",
           "sanitary": "preliminary",
           "civil": "needs_data"
         },
         "proofs": {                            # NEW — required references
           "dim_source_map": "proofs/dim_source_map_floor-1.json",
           "electrical_proof": "proofs/electrical_proof_floor-1.json",
           "sanitary_proof": "proofs/sanitary_proof_floor-1.json",
           "civil_proof": "proofs/civil_proof_floor-1.json"
         },
         "proof_hashes": {                       # integrity for proofs (like dxf sha256)
           "dim_source_map": "<sha256>",
           "electrical_proof": "<sha256>",
           ...
         },
         "disciplines": ["architecture","electrical","sanitary"]
       }
     ]
   }

REQUIREMENTS:

   MUST  every floor's manifest entry includes a "proofs" object listing the
         four proof files (dim_source_map, electrical_proof, sanitary_proof,
         civil_proof).
   MUST  proof file paths are relative to the ZIP root and exist in the ZIP.
   MUST  proof_hashes.<key> == SHA-256 of that proof file (integrity, like §6
         of Test Contract v2).
   MUST  if a discipline is absent on this floor (no E-* layers, no E source),
         the corresponding proof file MAY be omitted from manifest.proofs
         AND source_status_by_discipline.<discipline> = "needs_data" or
         "not_applicable".
   MUST  source_status (top-level per floor) = worst of source_status_by_discipline
         (roll-up rule from Test Contract v2 §5.6.1).

DIMENSION dim_id REQUIREMENT (clarifies Quality Gate §9):

   MUST  every DIMENSION entity that CONTRIBUTES to PASS_WITH_EVIDENCE
         (i.e., is asserted in §8.1 parser checks) carries XDATA:
         appid = "SCAFFOLD", { "dim_id": "<unique-key>" }
   MUST  dim_id is unique within the floor and references an entry in
         dim_source_map_floor-{N}.json
   MUST  dim_source_map_floor-{N}.json contains exactly one entry per
         dim_id that has been promoted to acceptance-level

   DIMENSIONS WITHOUT dim_id (informational dims, e.g., a quick reference
   measurement an engineer might add):
   MAY   exist on A-DIMS / C-DIMS
   MUST  NOT count toward PASS_WITH_EVIDENCE
   MUST  the parser logs them as "informational" in verdict.json (not failed,
         not counted toward PASS)

CONSEQUENCE for the count contract (Detail Spec §3):

   The "≥ 4 dimension strings per floor" rule (Detail Spec) NOW means:
   ≥ 4 dimension strings WITH dim_id (acceptance-grade). Informational dims
   without dim_id do not satisfy the count.

PARSER PROOF (extends Quality Gate §8.1):
   for floor in manifest.floors:
       proof_path = floor.proofs.dim_source_map
       assert proof_path in zip
       assert sha256(zip[proof_path]) == floor.proof_hashes.dim_source_map
       dim_map = json.load(zip[proof_path])
       dxf = ezdxf.read(zip[floor.dxf_file])
       dim_ids_in_dxf = {extract_dim_id(d) for d in dxf.dimensions if has_xdata(d)}
       dim_ids_in_map = {e.dim_id for e in dim_map.entries}
       assert dim_ids_in_map.issubset(dim_ids_in_dxf), \
           "dim_source_map lists ids that don't exist in DXF"
       # informational dims (no dim_id) → recorded, not counted
       informational = [d for d in dxf.dimensions if not has_xdata(d)]
       verdict.add_info(f"floor {N}: {len(informational)} informational dims")
```

---

# 9. Current Implementation Reality Matrix

```
Per feedback #9. Documents WHAT CONTRACT REQUIRES vs WHAT CODE/TEST CURRENTLY
SHOWS vs THE GAP. This is the matrix Cipher uses to plan Phase 24 implementation.

Cipher MUST update the "Current code evidence" + "Current test evidence" columns
during implementation. The "Gap" column drives the work queue.

(Code evidence cells reflect the review report — Omnia did not run rg directly
on the repo; values cited from the feedback are tagged "(per review)".)

| # | Requirement (contract) | Contract status | Current code evidence | Current test evidence | Gap | Owner |
|---|---|---|---|---|---|---|
| 1 | DIMSTYLE locked (SCAFFOLD-DIM-PLAN-1-50 etc.) | LOCKED (§6) | None — no DIMSTYLE registration found (per review) | None | Create DIMSTYLE in Assembler bootstrap; 5 variants per §6 table | Cipher |
| 2 | Lineweight per layer | LOCKED (§2) | LayerSpec has name/color/linetype only — no lineweight (per review: drawing_conventions.py L37) | None | Add lineweight field to LayerSpec; populate per §2 table | Cipher |
| 3 | Title block X-TBLK + 10 ATTRIB fields | LOCKED (§7) | Code uses A-TITLE + 6 MTEXT lines (per review: dxf_generator.py L776) | None — no ATTRIB readback test | Migrate to BLOCK SCAFFOLD-TITLEBLOCK on X-TBLK with 10 ATTDEFs; remove A-TITLE | Cipher |
| 4 | dim_source_map.json per floor + in manifest.proofs | LOCKED (§8) | None — file not emitted | None | Emit dim_source_map at generation time; add manifest.proofs + proof_hashes | Cipher |
| 5 | dim_id XDATA on every acceptance dim | LOCKED (§8) | None — DIMENSION entities carry no SCAFFOLD XDATA (per review) | None | Tag every promoted dim with dim_id at generation; informational dims left untagged | Cipher |
| 6 | Site boundary drawn in CAD | LOCKED (§1 → routed to X3) | Data mapped into DXFCompositionInput but not drawn (per review: exports.py L324) | None | Implement X3 site sheet OR draw site_boundary on a SITE layer in a dedicated DXF (NOT FLR-PLAN) | Cipher |
| 7 | Roof drawn in CAD | LOCKED (§1 → A7 sheet) | Same as #6 — mapped, not drawn (per review) | None | Implement A7 roof sheet generator | Cipher (needs roof model — Gen Impl Guide §4.7) |
| 8 | Footings drawn in CAD | LOCKED (§5 → C4 sheet) | Same as #6 — mapped, not drawn (per review) | None | Implement C4 foundation sheet generator | Cipher (needs grid/position — Gen Impl Guide §5.4) |
| 9 | Electrical layers (E-LIGHT/E-POWER/E-CIRC/E-PANEL/E-TEXT) | LOCKED (§2) | Code uses E-LITE/E-POWR; validator uses E-LIGHT/E-POWER (per review: format_validators.py L14 — name mismatch) | None for the canonical names | Migrate code to canonical E-LIGHT/E-POWER; remove E-LITE/E-POWR; add E-PANEL/E-TEXT | Cipher |
| 10 | Circuit XDATA (circuit_id, panel_ref, etc.) | LOCKED (§3) | None — Electrical contributor draws layer only, no entity XDATA (per review) | None | Add XDATA per §3 schema; emit electrical_proof_floor-N.json | Cipher |
| 11 | Sanitary layers (S-PIPE/S-FIXT/S-VENT/S-TEXT) | LOCKED (§2 — single S-PIPE, not split CW/DR/VT) | Code uses S-PIPE-CW/DR; validator uses S-PIPE (per review — name mismatch) | None | Migrate to single S-PIPE; differentiate via pipe_type XDATA per §4 | Cipher |
| 12 | Pipe XDATA (route_id, pipe_type, diameter, slope) | LOCKED (§4) | None (per review) | None | Add XDATA per §4 schema; emit sanitary_proof_floor-N.json | Cipher |
| 13 | Civil layers (C-GRID/C-COL/C-FOOT/C-BEAM/C-DIMS/C-TEXT) | LOCKED (§2 — NEW) | None — no Civil layers in prior tables (per review) | None | Add Civil layers to drawing_conventions; contributor for C-*; emit civil_proof_floor-N.json | Cipher (gated on Civil calc — Gen Impl Guide §5.1 product-fix) |
| 14 | post-deploy CAD quality job + verdict.json gate | LOCKED (Quality Gate §13 + Test Contract v2 §5.11.2) | None — only file-open + semantic shallow tests today (per review) | None | Add .github/workflows/post-deploy-live.yml job; implement emit_verdict + assert_verdict.js per Quality Gate §13 + Test Contract v2 §5.11 | Cipher |
| 15 | Layer naming canonical lock (no legacy at gate) | LOCKED (§2) | Legacy names live in multiple files (per review: dxf_generator.py, format_validators.py — mismatched) | None — no test rejects legacy names | Add layer-canonical check in parser proof (§2); migrate code to canonical; FAIL on legacy at gate | Cipher |
| 16 | source_status_by_discipline in manifest | LOCKED (§8) | manifest has top-level source_status only (per review) | None | Add per-discipline status; roll up to top-level (worst-wins) | Cipher |
| 17 | scale bar geometry + readback | LOCKED (Quality Gate §5.8 + §2 → X-SCBAR) | None — scale bar not generated (per review) | None | Generate scale bar block; assert geometry-to-label match | Cipher |
| 18 | viewport scale proof | LOCKED (Quality Gate §5.1) | Only text label (per review) | None | Create paperspace layouts with viewports at declared scale | Cipher |
| 19 | Cross-artifact dim agreement (BIM ↔ PDF ↔ DXF) | LOCKED (Quality Gate §9) | None — no shared key (per review) | None | dim_id key (§8) + cross_artifact.py per Quality Gate §13 | Cipher |
| 20 | Cross-references appended to 3 prior docs | LOCKED (§10) | rg shows Quality Gate name in itself + graph only — not in prior docs (per review) | n/a (docs) | Append the sentences from §10 to the 3 docs | Doc owner |

LEGEND:
   "None (per review)" = the review of the live repo did not find that artifact;
   Omnia did not independently run rg. If the review's claim is wrong, the cell
   updates to the actual file/line citation, not "None".
   Owner "Cipher" = code implementer; "Doc owner" = whoever owns the prior docs.
```

---

# 10. Cross-Reference Snippets (G10 feedback)

```
Per feedback: prior docs were not updated. Below are the EXACT short snippets
to append (text-only) to each prior doc — no content rewrite. Doc owner adds
each at the marked location.

──────────────────────────────────────────────────────────────────────────────
A. APPEND to SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md
   at the END of §5.11.2 (post-CD gate description):

   "Phase 24 acceptance extends this gate with CAD drafting quality checks per
    `SCAFFOLD_CAD_QUALITY_GATE.md` (scale viewport proof, dimension correctness,
    DIMSTYLE lock, lineweight, title block X-TBLK with ATTRIB, scale bar)
    and the Hardening Pass `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` (canonical
    layer lock for A/E/S/C/X, electrical/sanitary/civil entity-level XDATA
    proof, dim_source_map in manifest.proofs, dim_id XDATA on acceptance
    dimensions, DIMSCALE fixed-scale-per-layout lock, current implementation
    reality matrix). The post-CD gate fails closed on any of these MUSTs."

──────────────────────────────────────────────────────────────────────────────
B. APPEND to SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md
   at the END of §3.1 (Layer Naming table) AND §3.5 (Title block vs viewport):

   END of §3.1:
   "Layer name CANON and per-layer LINEWEIGHT are locked in
    `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` §2. The table here (color +
    linetype) is preserved for reference; the Hardening Pass adds lineweight
    and Civil layers (C-GRID/C-COL/C-FOOT/C-BEAM/C-REBAR/C-DIMS/C-TEXT),
    resolves Electrical naming (canonical E-LIGHT/E-POWER + new
    E-PANEL/E-TEXT), and consolidates Sanitary into a single S-PIPE layer
    differentiated by pipe_type XDATA."

   END of §3.5:
   "Title block fields, layer (X-TBLK canonical; A-TITLE is legacy and FAILs
    the gate), and ATTRIB parser proof are specified in
    `SCAFFOLD_CAD_QUALITY_GATE.md` §5.7 and locked in
    `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` §7."

──────────────────────────────────────────────────────────────────────────────
C. APPEND to SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md
   at the END of §1.2 (Dimension String Requirements):

   "Per-document MUST counts, dimension value tolerance (mm), DIMSTYLE name +
    DIMSCALE-per-layout, arrowhead/tick style, lineweight per layer, title
    block X-TBLK + ATTRIB, and dim_id XDATA requirements for acceptance
    dimensions are locked in `SCAFFOLD_CAD_QUALITY_GATE.md` §5-§9 and refined
    in `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` §2-§8. Informational
    dimensions (no dim_id XDATA) do not count toward the ≥4 dimension-string
    target in §3 of this doc."

──────────────────────────────────────────────────────────────────────────────

CIPHER / DOC OWNER ACTION:
   Add these three snippets verbatim. Verification: `rg SCAFFOLD_CAD_QUALITY_GATE`
   across the repo MUST find references in the three target docs (not only
   in the Quality Gate doc + Hardening doc themselves).
```

---

# 11. Updated Acceptance Matrix Rows (extends Quality Gate §12)

```
Quality Gate §12 had 25 rows. The Hardening adds these rows (numbered to
continue from 25):

| # | Requirement | Source doc | Source data required | Parser check | Live artifact | Status bar |
|---|---|---|---|---|---|---|
| 26 | Canonical layer names only (no legacy aliases) | Hardening §2 | none | doc.layers set ⊆ canonical | floor-N.dxf | MUST |
| 27 | Civil layers present when civil source exists | Hardening §2 + §5 | civil.{columns,beams,footings} | C-* layers exist + entities | floor-N.dxf | MUST (conditional on civil source) |
| 28 | Electrical entity XDATA (device_id/circuit_id/panel_ref) | Hardening §3 | electrical.devices + circuits | XDATA per entity + electrical_proof JSON | floor-N.dxf + proofs/ | MUST (conditional on E source) |
| 29 | Circuit polyline typed vertices | Hardening §3 (extends Composition v2 §4.3) | route source | vertex kinds set | floor-N.dxf | MUST |
| 30 | Panel symbol XDATA + main_breaker | Hardening §3 | electrical panel data | INSERT XDATA on E-PANEL | floor-N.dxf | MUST |
| 31 | Sanitary pipe XDATA (route_id/type/diameter/slope) | Hardening §4 | sanitary routes | XDATA per pipe + sanitary_proof JSON | floor-N.dxf + proofs/ | MUST (conditional on S source) |
| 32 | Fixture connection proof (no orphan fixtures) | Hardening §4 | fixtures + routes | connected_routes resolve | sanitary_proof JSON | MUST |
| 33 | Pipe direction arrow + slope label on drainage | Hardening §4 | route DR data | label regex + arrow block | floor-N.dxf | MUST (conditional) |
| 34 | Civil grid + columns + footings + beams XDATA | Hardening §5 | civil.* member design | XDATA per entity + civil_proof JSON | floor-N.dxf + proofs/ | MUST (conditional on civil source) |
| 35 | Column ↔ footing id resolution (no orphans) | Hardening §5 | civil.columns + footings | id cross-reference | civil_proof JSON | MUST |
| 36 | DIMSTYLE matches layout scale (no mismatch) | Hardening §6 | scale decision | dim.dimstyle vs layout scale | floor-N.dxf | MUST |
| 37 | Title block on X-TBLK with BLOCK + 10 ATTDEFs | Hardening §7 | spec + lineage | INSERT "SCAFFOLD-TITLEBLOCK" + attribs | layouts | MUST |
| 38 | No A-TITLE legacy layer entities | Hardening §7 | none | layer scan | floor-N.dxf | MUST |
| 39 | dim_source_map in manifest.proofs + hash | Hardening §8 | dim_id mapping | manifest fields + sha256 | manifest.json + proofs/ | MUST |
| 40 | dim_id XDATA on every acceptance DIMENSION | Hardening §8 | source map | XDATA per dim | floor-N.dxf | MUST |
| 41 | manifest source_status_by_discipline + roll-up | Hardening §8 | per-discipline status | manifest schema | manifest.json | MUST |
| 42 | Site_boundary routed to X3 (not FLR-PLAN) | Hardening §1 + §9 row 6 | site source | sheet identity | x3.dxf | MUST (when X3 emitted) |
| 43 | Roof routed to A7 (not FLR-PLAN) | Hardening §1 + §9 row 7 | roof source | sheet identity | a7.dxf | MUST (when A7 emitted) |
| 44 | Footings routed to C4 (foundation sheet) | Hardening §1 + §9 row 8 | civil.footing | sheet identity | c4.dxf | MUST (when C4 emitted) |
| 45 | Cross-reference snippets present in 3 prior docs | Hardening §10 | n/a | rg verification | docs | SHOULD (doc-only) |
```

---

# 12. Glossary Updates (extends Quality Gate §2)

| Term | Meaning |
|---|---|
| **canonical layer name** | The single accepted layer name at gate (Hardening §2 table). |
| **legacy alias** | A historical layer name (E-LITE, S-PIPE-CW, A-TITLE) deprecated; FAILs gate. |
| **discipline overlay** | A discipline's layers added to a floor's modelspace; same coords. |
| **circuit_id / route_id** | XDATA key on E-CIRC / S-PIPE entities; matches proof JSON. |
| **home_run** | A circuit vertex marking the run back to its panel. |
| **panel_ref** | XDATA key on an electrical device pointing to its panel symbol. |
| **wire size label** | E-TEXT text near a circuit stating wire cross-section (e.g., "2.5 mm²"). |
| **pipe_type** | XDATA value ∈ {CW, HW, DR, VT} differentiating pipes on the S-PIPE layer. |
| **diameter label** | S-TEXT text near a pipe stating Ø in inches or mm. |
| **slope label** | S-TEXT text near a drainage pipe stating slope ratio (e.g., "1:100"). |
| **flow arrow** | An arrow on a drainage pipe indicating downstream direction. |
| **cleanout vertex** | A pipe vertex of kind "cleanout" — drainage code requirement. |
| **column_id / footing_id / beam_id** | XDATA keys on Civil entities; matched in civil_proof. |
| **grid_ref** | Grid intersection id (e.g., "A-1") an entity is positioned at. |
| **orphan entity** | A device/fixture/column/footing whose required reference does not resolve. |
| **DIMSCALE-per-layout** | MVP DIMSTYLE strategy: each layout scale has its own DIMSTYLE name. |
| **annotative DIMSTYLE** | Multi-scale DIMSTYLE; **not used in MVP** (Hardening §6 lock). |
| **proofs/** | ZIP subdirectory holding per-floor proof JSON files (Hardening §8). |
| **source_status_by_discipline** | Per-discipline status enum in manifest (Hardening §8). |
| **informational dim** | A DIMENSION without dim_id XDATA; does NOT count toward PASS. |
| **acceptance dim** | A DIMENSION with dim_id XDATA, referenced in dim_source_map. |
| **reality matrix** | Table mapping contract → current code → current test → gap (Hardening §9). |
| **migration deprecation** | Legacy-name removal allowed only with a one-cycle deprecation log. |

---

## Self-Audit (machine-checked — run from repo root)

```bash
# scripts/verify/audit_cad_quality_hardening.sh
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DOC="${1:-$ROOT/src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md}"
[[ -f "$DOC" ]] || { echo "DOC not found: $DOC — fix path"; exit 2; }

required=(
"## 0. Completeness Contract"
"# 1. One-House Combined CAD Discipline Contract"
"# 2. Expanded Layer + Lineweight Table"
"# 3. Electrical Proof"
"# 4. Sanitary Proof"
"# 5. Civil / Structural Proof"
"# 6. DIMSCALE Wording Lock"
"# 7. Title Block"
"# 8. dim_source_map"
"# 9. Current Implementation Reality Matrix"
"# 10. Cross-Reference Snippets"
"# 11. Updated Acceptance Matrix Rows"
"# 12. Glossary Updates"
)
miss=0
for h in "${required[@]}"; do
  grep -qF "$h" "$DOC" || { echo "MISSING: $h"; miss=$((miss+1)); }
done
echo "missing=$miss of ${#required[@]}"
[ "$miss" -eq 0 ] && echo "AUDIT PASS" || echo "AUDIT FAIL"

# Discipline checks
echo "MUST count:    $(grep -c MUST "$DOC")"
echo "SHOULD count:  $(grep -c SHOULD "$DOC")"
echo "MAY count:     $(grep -cE '^\s*MAY ' "$DOC")"
echo "Civil layers:  $(grep -cE 'C-COL|C-FOOT|C-BEAM|C-GRID|C-DIMS' "$DOC")"
echo "circuit_id:    $(grep -c circuit_id "$DOC")"
echo "pipe diameter: $(grep -c diameter "$DOC")"
echo "DIMSCALE lock: $(grep -c DIMSCALE "$DOC")"
echo "X-TBLK canonical: $(grep -c X-TBLK "$DOC")"
echo "proofs/ dir:   $(grep -c 'proofs/' "$DOC")"

[ "$miss" -eq 0 ]
```

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-22 | Omnia + นายท่าน | Hardening Pass: 10 feedback items — combined discipline contract, Civil layers + lineweight extension, electrical/sanitary/civil entity-level XDATA proof, DIMSCALE wording lock, X-TBLK title block lock, dim_source_map ZIP path + manifest field, current implementation reality matrix, cross-reference snippets for 3 prior docs |

---

## End of Hardening Pass

```
The 10 gaps the feedback identified, closed:

  1. Combined CAD discipline contract        → §1 (FLR-PLAN-DXF = composite A/E/S/C/X overlay)
  2. Layer table expanded + canonical lock   → §2 (A/E/S/C/X with lineweight + legacy aliases)
  3. Electrical proof depth                  → §3 (circuit_id/panel_ref/home_run/wire label MUSTs)
  4. Sanitary proof depth                    → §4 (route_id/diameter/slope/fixture connection MUSTs)
  5. Civil/Structural proof                  → §5 (grid/column/footing/beam + ids — NEW)
  6. DIMSCALE wording lock                   → §6 (fixed-scale-per-layout, MVP; no annotative)
  7. Title block X-TBLK lock                 → §7 (BLOCK with 10 ATTDEFs; A-TITLE = legacy = FAIL)
  8. dim_source_map ZIP location + manifest  → §8 (proofs/ dir + manifest.proofs + hashes)
  9. Reality matrix                          → §9 (20 rows: contract / code / test / gap / owner)
 10. Cross-reference snippets to 3 prior docs → §10 (verbatim text to append)

The contract is now READY for Cipher to implement Phase 24 against. The
acceptance bar is unambiguous; the legacy/canonical naming clash is resolved
in writing; the missing discipline (Civil) has a complete layer + entity +
proof schema; and the dim_source_map has a precise package path and integrity
hash. No code or test was edited.

Status: DOC_READY_FOR_IMPLEMENTATION (extension of Quality Gate v1.0).
```

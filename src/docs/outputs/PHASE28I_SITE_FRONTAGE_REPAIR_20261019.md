# Phase28I Source Edge / CAD / PDF Frontage Repair

## Current Executed State

Bounded repair implemented, Goal ACTIVE. Corrected source/PDF RED4FAIL2PASS and
actual API9FAIL1PASS preceded the frontage changes. Added depth/page containment
RED2FAIL6PASS/API4FAIL8PASS preceded the numeric/sheet repair. Current new unit
8PASS2.53s; actual PostgreSQL/API12cases2FAIL10PASS46.83s, no errors/skips and
observed exits0/1. The retained failures are building_setback and
roof_lot_containment; single_frontage now passes. No test was deselected.
Annotation289PASS40.21s and actual full CAD3API PASS386.19s;3actual A-ARCH files
each have exactly one source-matched road edge and20power sheets rechecked.
Existing site validation27unit PASS/API2FAIL8PASS33.96s, compatibility194unit
PASS1.86s/74service-API PASS17.85s, retained document contracts39PASS1.43s.
Compatibility includes existing injected controls, not blanket no-mock proof.
Independent audit exit0 binds4actual downloaded PDFs,2direct DB readbacks,
3real-PDF negative controls and91distinct recorded owned projects absent.
Source1025files stable during each cohort; later metadata instrumentation and
legacy test-only corrections are explicitly bound, all runtime producers unchanged.

Visual inspection and an independent retained-download checker additionally
confirm X3_FOOTPRINT_TOPOLOGY RED on all4actual PDF/source pairs: ring
self-intersection at source(6,8)m. This already existed in all6pre-repair actual
source records. It is a distinct OPEN product defect, NOT a new unit PASS, a
repair introduced here or full Unit/Integration/E2E coverage. Footprint repair
has not started. Road/scale/page checks do NOT establish usable full X3 output.

Fresh spec/create/revise produces one OUTGOING source edge, loader fallback
retains unknown width and PDF draws each resolved road once. Confirmed/user
polygons and immutable historical snapshots are not rewritten. Old recorded
two-flag input stays intact as a sensitivity case, not relabeled fixed evidence.
X3 selects a fitting standard landscape sheet at unchanged1:50 (10x20m and
canonical16x20m needA1), reports the actual sheet/scale in metadata, uses the
adjacent source depth edge and its midpoint. No room/device/roof/source value,
plot size, engineering calculation, font size or routing budget changed.

## Task Identity And Authority

2026-10-19 Artesia; canonical dirty SCAFFOLD_canvas_detail worktree. Previous
goal turn was PROGRESS: actual source validation repaired and evidence bound;
Goal ACTIVE. Read Goal attachment, AGENTS/current plan/STATE, source validation
packet, original16Oct report A-101item3, orientation RCA and source consumers.
Relevant CAD/graph/PDF skills and source/native/live boundaries remain active.
No reviewer/subagent, user-project edits, migration or deployment authorized.

## RCA Before Production Changes

1. brief_materialization._ensure_site_boundary marks BOTH bottom rectangle
   vertices is_road_frontage=True. exports._map_dxf_composition interprets each
   flag as outgoing edge(index,index+1), so one intended road becomes two edges.
   SiteBoundaryVertex is an ordered polygon; exports' edge semantics are already
   shared by CAD. Mark only the outgoing start of the single derived road.
   Preserve confirmed/user-owned polygons, explicit corner-road inventory,
   dimensions, origin and orientation; do not guess another road or move geometry.
2. geometry_loader._parse_road_frontages reads explicit project road rows only,
   dropping source flags used by CAD. _geometry_payload_from_loaded_rows gives
   an empty road list for ordinary source flags; real X3 downloads can have no
   road ink despite CAD roads. Fallback must interpret exactly those same ordered
   source flags. A flag supplies no width, so keep width unknown, not8m.
3. SitePlanGenerator._draw_site_sheet nests all road rows inside every flagged
   vertex. This multiplies every road when multiple flags exist and draws none
   if explicit road rows exist without flags. Draw each resolved road row ONCE.
4. Direct DB geometry loader currently initializes roads empty. Reuse its loaded
   ordered site rows for the same fallback (not an extra DB schema or query).

This does not resolve the separate local-Y-front versus facade+Y disagreement,
setback/building placement or roof containment. No arrow/title flip, room shrink,
setback reduction, extra plot area or safety/legal interpretation is part of
this dependency repair. Preserve the old actual REDs until their own root fix.

## Acceptance Contract

|ID|Level|Criterion|
|---|---|---|
|FR1|MUST|Actual Brief/create and revision source has one outgoing road edge; CAD mapper/site contributor and source inventory agree without changing site coordinates|
|FR2|MUST|Actual PDF source loader preserves explicit roads and falls back to actual ordered flags; missing width remains None, no invented8m|
|FR3|MUST|Actual X3 PDF has exactly one ink path per resolved road, including corner/explicit-no-flag inputs, measured lengths retain actual declared1:50|
|FR4|MUST|New no-mock unit and real PostgreSQL/API/download assertions reproduce RED before producer changes; existing controls/regressions remain, owned cleanup exact|
|FR5|MUST|Building/roof/compass/report/native/full-suite/exact-SHA CI/Cloud/live remain OPEN; no whole-phase PASS from this bounded repair|

## Verification State At Packet Creation

No new tests or production repair executed yet. Add source-backed real PDF
ink/count/scale controls and actual API create/revise/download checks, run RED,
retain raw logs/exits and freeze source before changing producers. Historical
3site API failures are genuine; do not replace them with a narrower test and
claim all site geometry now correct. Subsequent execution results belong below.

### Initial Test-Oracle Correction (before production)

First6unit run5FAIL1PASS included an incorrect1:100oracle for the existing X3
PDF. Its DEFAULT_DRAWING_SCALE/title actually specify1:50. The flag-count1case
failed only this mistaken expectation; do not count it as product RED. Correct
the independent reader to verify declared1:50 and actual200/400mm road vectors,
rerun genuine missing/duplicated ink failures before production. Original logs
remain scratch/report-site-frontage-red-20261019. Add actual direct-DB reader
coverage, since source inspection shows that separate path initialized roads
empty. These vector checks do not prove road/page visibility or clipping;
X3's fixed A3 framing and the broader PDF layout/compass/setback issues remain
OPEN, not silently approved by a vector-length pass.

### Follow-Up Numeric RCA (before depth repair)

Initial frontage repair has6unit PASS/actual API2FAIL8PASS40.86s; only the
retained building/roof bounds remain in that cohort. While inspecting the
actual X3 PDF producer, Lot Depth reads vertex3-to2, the rectangle's opposite
WIDTH edge. It prints10m for the real10x20m source. Add genuine unit and actual
download number RED before changing it. Depth must use the adjacent1-to2edge
and its actual midpoint, not a copied width, fixed20m or a scale change.
This is a newly confirmed RCA hypothesis until the new assertions execute;
existing six green frontage tests did not cover depth and are not proof of
all cross-document numbers. Extend FR3 with actual width/depth text from source.

### Fixed-Scale Page Fit RCA (before sheet/depth repair)

Depth RED cohort:1unit FAIL6PASS/API4FAIL8PASS45.44s;2new download checks fail
because depth is absent from visible page text. The PDF content producer also
uses the wrong width edge. Independent source/paper inspection shows20m depth
needs400mm at declared1:50, exceeding297mm A3 height even before protected bands.
The old vector-only tests can see off-page operators and do not prove visibility.
Add a genuine boundary/page containment RED, then select the smallest standard
landscape ISO A sheet that fits current source/context at EXACT1:50, preserving
font sizes and geometry. Metadata must identify the actual sheet. No scale
reduction or number rewrite to fit. Full PDF label/compass/layout still separate.

## Changed Files And Review Notes

|File / function|Change / source responsibility|
|---|---|
|brief_materialization.py / _ensure_site_boundary|Only the generated outgoing road-start vertex is marked; existing ownership guard unchanged|
|generators/geometry_loader.py / _parse_road_frontages, load_geometry_from_db|Ordered source flags fallback shared by snapshot and direct DB path; nullable unknown width instead of fictitious8m|
|generators/site_plan_generator.py / _draw_site_sheet, _site_bounds, _site_sheet, generate|One path per resolved road; unchanged physical scale, source bounds select actual ISO sheet; depth from adjacent source edge/midpoint|
|tests/helpers/report_site_frontage.py|Real PDF vector count/length/title and boundary/page containment, not existence-only checks|
|tests/unit/test_phase28i_site_frontage.py|Hash-bound actual source replay, explicit corner/no-flag inputs, unknown width and off-page/number assertions|
|tests/integration/test_phase28i_site_frontage.py|Actual Brief/revision/run/PostgreSQL/source/X3 generate/download; no core mocks or route interception|
|tests/semantic/test_phase_23_6_contracts.py / X3 sheet check|Old fixed-A3 assertion conflicts with genuine off-page RED; now requires actualA1 at same1:50 for canonical16x20source, retaining other assertions|
|tests/semantic/test_geometry_document_content.py / X3 sheet check|Same physical-fit correction with exact A1/1:50 assertions; unrelated A6/A7 checks preserved|

The HEAD diff includes older dirty work. New runtime repair is only the three
producer files above. Do not stage/revert unrelated changes or relabel every
legacy compatibility test as no-mock acceptance.

## Known Risks And Next Dependencies

Visual inspection of actual API X3 page after the bounded repair exposes a
separate CRITICAL footprint topology defect: shaded building polygon connects
unordered exterior-wall endpoints across floors, making crossing/bow-tie fill.
geometry_loader._parse_building_footprint and the direct-DB footprint builder
both collect unique endpoints in query order; SitePlanGenerator closes that
list as one polygon. This is not a legitimate building boundary and was NOT
proved by the road/count/scale tests. Before any footprint repair, independently
check real saved source coordinates and actual PDF fill-path topology with
Shapely, bind all actual downloaded hashes, save genuine RED/full trace.
Do not replace with a bounding box or invent missing stair/slab floor surfaces.
Next repair needs source-owned floor/region rings, holes/components and explicit
missing topology, together with physical site placement constraints.

- Current building coordinates were packed from local0,0 with a soft10m row
  target; materialize_brief_to_rooms does not supply lot/setback hard_bounds_m
  to generate_layout. Source stairs reserve their WCS rectangle at0,0 too.
  The10m source footprint cannot be fixed by translation into its actual6m-wide
  setback envelope. Need a source-owned bounded packing/placement contract for
  rooms, stairs and all downstream geometry, or explicit non-buildable status.
  Do not shrink source rooms/setbacks, enlarge lot, or move confirmed geometry.
- Roof is generated around that out-of-envelope footprint with real overhang;
  fix source placement/roof constraints, not trim/lower eaves just for a test.
- Road access still uses localY0 while facade FRONT uses+Y. This repair corrects
  edge multiplicity, NOT compass/entry/road/setback frame agreement. The N/E/S/W
  orientation gate remains OPEN/previously RED; do not reverse a glyph alone.
- X3 page-border checks do not close every label collision, minimum font size,
  title-block/footer, north/setback geometry, survey/nonrectangular intent or
  document number/price issue. Broader PDF/Excel/BOQ/full36report and historical
  sanitary hash, full local/native/Ref80/exact-SHA CI/Cloud/live remain OPEN.
- No migration, user-project mutation, push/deploy or Actions-storage upload.
  Human actual CAD editing remains DEFERRED, not PASS.

## Evidence Matrix / Verification Log

All commands ran in D:/Linux_Work/SCAFFOLD_canvas_detail using
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8. Actual pytest commands,
exits, dependency hashes and raw traces are retained in each cohort directory.

|Requirement|Evidence|Status|Gap|
|---|---|---|---|
|FR1|Actual create/revise source, DB readback,3downloaded A-ARCH road vectors|BOUNDED_LOCAL_PASS|Historical immutable inputs/compass/site placement not fixed|
|FR2|Flag fallback and nullable width tests;2actual direct DB sources|BOUNDED_LOCAL_PASS|Not every survey/nonrectangular/legacy metadata path|
|FR3|4actual API PDF downloads, visible10/20m, declared1:50/vector lengths/page bounds/API metadataA1;corner variants|BOUNDED_LOCAL_PASS|Footprint self-intersects; typography/title/footer/compass still OPEN|
|FR4|Genuine corrected RED,39retained docs,194+74compatibility,289annotation+3actualCAD;91recorded projects absent|PARTIAL|Full suite/Cloud/UI/isolation not proved|
|FR5|Actual site2API FAIL and4retained-download footprint RED|FAIL / NEEDS_EVIDENCE|Not ready to deploy/close Goal|

|Cohort prefix scratch/report-site-frontage-|Actual result|Exit|
|---|---|---|
|corrected-red-20261019|Unit4FAIL2PASS2.97s/API9FAIL1PASS41.94s|1/1|
|repair-20261019|Unit6PASS2.90s/API2FAIL8PASS40.86s|0/1|
|depth-red-20261019|Unit1FAIL6PASS2.77s/API4FAIL8PASS45.44s|1/1|
|page-red-20261019|Unit2FAIL6PASS2.82s/API4FAIL8PASS44.77s|1/1|
|verified-20261019|Unit8PASS2.53s/API2FAIL10PASS46.83s; actual export metadataA1/50 checked|0/1|
|validation-20261019|27PASS/API2FAIL8PASS33.96s|0/1|
|compatibility-20261019|194PASS/74PASS; includes existing injected controls|0/0|
|power-20261019|289PASS40.21s/3actual fullCAD PASS386.19s|0/0|
|documents-verified-20261019|39retained document/input contracts PASS1.43s|0|
|footprint-red-20261019|4actual saved PDF/source rings self-intersect, full assertion traceback retained|1|

Earlier geometry_documents.log1FAIL38PASS exposed the outdated fixed-A3-only
assertion, not a reason to revert scale-preserving page fit. During its correction
Artesia accidentally patched repeated blocks in unrelated A6/A7 tests; the first
documents-final run2FAIL37PASS captures that own test-edit error. Only those own
changes were restored; final diff touches X3 only and all39checks pass. These
instrumentation failures are NOT product RED. Original initial1:100oracle error
is also preserved; no false pre-repair scale defect is claimed.

- [Independent actual-file/source/cleanup receipt](../../../scratch/report-site-frontage-verified-20261019/receipt.json): SHA256 f28e8ae892a786c21f203de8132bb18db1c9eb9adcb6a69ba14310479a813e4e
- [Actual API log with2retained site failures](../../../scratch/report-site-frontage-verified-20261019/api.log)
- [Full new footprint assertion traceback](../../../scratch/report-site-frontage-footprint-red-20261019.log)
- [Actual footprint source/PDF readback](../../../scratch/report-site-frontage-footprint-red-20261019/readback.json): SHA256 e868a7b30b2239a0e9b4eddd806f09d6647f6c8c32179fe082d78eec4fa6a8d8
- [Actual X3 page inspected, NOT native CAD or accepted full PDF](../../../scratch/report-site-frontage-verified-20261019/api/test_actual_single_frontage_so4/actual-X3-page.png)
- [Retained39document checks](../../../scratch/report-site-frontage-documents-verified-20261019/unit.log)

Selected changed modules/tests/auditors Ruff and scoped git diff --check pass.
No all-local100%, native/Ref80, full-document, CI/Cloud/live or LOD350 claim.

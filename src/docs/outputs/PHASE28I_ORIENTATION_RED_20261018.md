# Phase28I - Actual Site / Facade Compass RED

## Task Identity

2026-10-18 Asia/Bangkok; Artesia self-test/self-review; STOP protocol Phase3.
Canonical dirty worktree D:/Linux_Work/SCAFFOLD_canvas_detail, HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. Goal ACTIVE, full36baseline incomplete.
No production fix, push/deploy, native or Cloud acceptance.

## Authority References And Context Receipt

AGENTS/active28-SPEC/28-CONTEXT/28I-PLAN/referenced Goal, ROADMAP/STATE,
original Obsidian16Oct Report issuse item1/R16-A101-2, root-cause amendment,
LIVE_ACCEPTANCE_TEST_PROTOCOL/REVIEW_PACKET_CONTRACT and CAD_DOCUMENT_SKILL_ROUTING.
Relevant CAD/aether-scaffold/graph skill context remains applicable; no reset
or external reviewer/subagent. CodeGraph _ensure_site_boundary587-661 and exact
source inspection traced site source -> runtime/export -> actual site/facades.
RCA Site / Facade Orientation RCA Before New Tests was recorded before tests.
Its later setup correction is retained, not hidden behind the final RED.

## Acceptance Contract

1. MUST: use hash-verified actual recorded source through real export hydration,
   and fresh actual Brief/API spec revision/design/PostgreSQL input for N/E/S/W.
2. MUST: render actual site and all four facade contributors, save/reopen actual
   DXF, preserve source geometry and use the effective frozen runtime orientation.
3. MUST: independently read actual north-vector direction, visible role/bearing
   titles, emitted wall projection/baseline/source Z and actual site dimensions.
4. MUST: select the road containing the sourced access marker, derive its outward
   compass vector from actual emitted north and compare with declared FRONT.
   Do not assume first road is primary or fix only the N glyph/title.
5. MUST: reject isolated real-DXF arrow/title/wall/road/number corruptions and
   retain genuine logs/exits, full API source/lineage hashes and owned cleanup.
6. NON_GOAL: final package WCS transform, native printed scale, all facade/opening/
   hidden-line coverage, surveyed frontage/road width and roof bearing approval.

## Verified RCA

_site_design_intent fixes access/utilities at localY0; _ensure_site_boundary flags
lower/next edges as frontage. The canonical facade model uses local+Y asFRONT.
The emitted source access lies on the lower edge, whose outward normal islocal-Y.
With the actual north arrow, that is opposite the FRONT title in all four inputs.

The selected orientation itself propagates correctly with the canonical
site.front_orientation API field. RuntimeSpec FIELD_MAP freezes it into flat
orientation; exports passes that frozen runtime to generators. Do NOT diagnose
an orientation adapter bug from this turn's initial noncanonical test input.

| Requested / actual runtime | FRONT title | Actual access-edge outward compass | Error |
|---|---|---|---|
|north|FRONT ELEVATION - NORTH|south|(180deg)|
|east|FRONT ELEVATION - EAST|west|(180deg)|
|south|FRONT ELEVATION - SOUTH|north|(180deg)|
|west|FRONT ELEVATION - WEST|east|(180deg)|

Actual source access is(5000,0)mm on lower edge0-1 in this report input; its
containing edge is selected geometrically, not by hardcoded edge/project ID.
Both emitted frontage rows remain in the source inventory: the separate duplicate
frontage defect is not hidden by choosing the actual access-containing one.

Independent controls verify actual north vector and all four visible titles,
every emitted facade wall's coordinate/Z bounds and projection baseline length,
site boundary coordinates and numeric10.00/20.00m dimension text. They retain
source geometry; these are not proof all visible/hidden walls/windows were drawn.

Corrective work must reconcile a shared frontage datum across layout/entrance,
road/access/utilities/setbacks, facade labels and later WCS transformations.
Blindly reversing N, swapping FRONT/REAR text or rotating source geometry to hide
the inconsistency is not an accepted repair or survey interpretation.

## Changed Files

| File | Scope / reason |
|---|---|
|src/backend/tests/helpers/report_orientation_cad.py|Real site/facade render and independent actual north/title/projection/dimension/road-access compass reader|
|src/backend/tests/services/test_phase28i_report_orientation.py|Four-direction control/RED cases and5altered-real-output sensitivity cases|
|src/backend/tests/integration/test_phase28h_design_run_roundtrip.py|4real API canonical orientation revisions/design sources and actual contributor DXFs|
|scratch/run_phase28i_sanitary_baseline.py|Explicit orientation family; prior targets/default retained|
|scratch/audit_phase28i_orientation_baseline.py|Independent actual-file/source/JUnit/exits/cleanup receipt|
|RCA/coverage/Goal/phase/Obsidian|Executed orientation defect and invalid initial setup classification|

No product renderer, source mapper, schema, WCS transform, calculator or placement
was repaired. Earlier dirty production edits predate this continuation. Unit
display variants keep actual local source geometry; fresh API revisions separately
prove four actual runtime values. No fabricated calculator/generator/API outputs.

## Evidence Matrix

| Requirement | Actual evidence | Status | Remaining gap |
|---|---|---|---|
|1/2|Actual recorded mapper;4fresh canonical API values; full actual source hashes/DXFs|EVIDENCE_BOUND|Not downloaded complete package/native/Cloud|
|3|Actual north/title/emitted wall XYZ/baseline/site numeric controls|BOUNDED_CONTROL|Not all facade/window/hidden-line coverage or plotted scale|
|4|4unit+4fresh API actual access-edge/FRONT differences180deg|ASSERTION_RED|Source/frame coordination remains uncorrected|
|5|5corruption controls;1003source freeze;17DXFs reopened;12owned projects absent|EVIDENCE_BOUND|Not full regression, actual CI/Cloud|

## Verification Log

Cwd D:/Linux_Work/SCAFFOLD_canvas_detail. Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8. Actual API uses owned
local PostgreSQL55439. No core mocking, request interception, skips/xfail, swallowed
errors or project-specific production branches. Full logs include all failures.

1. Initial scratch/report-orientation-baseline-20261018:
   unit4FAIL8PASS6.19s;API4FAIL20.15s,0errors/skips, exits1/1.
   Unit has actual four-direction compass RED. API north reaches compass RED,
   but other3are INVALID_VARIATION_SETUP: site.orientation is not the runtime's
   canonical site.front_orientation field. They are NOT requested-direction RED.
   Source1003files unchanged, manifest SHA256
   a0c2562ec1a3f4b86d874dc2a99a837821d8befa35f9a0c615f0181dd4b2a9aa.
2. Strengthened scratch/report-orientation-proof-20261018 added actual dimensions/
   baselines and wrong-number sensitivity: unit4FAIL9PASS5.48s/API4FAIL19.33s,
   same3invalid API variation setups.1003source files unchanged, manifest
   c837214b8083a3d6705c2b1d1ea62d4d125044fe1c441d60dd0b0c419b28997e.
   Independent audit exit1 because only1API geometry readback existed; full
   audit-first.log preserved. No receipt or false four-direction API success.
3. Corrected TEST SETUP ONLY to canonical site.front_orientation and corrected
   auditor to read flat frozen runtime orientation. Capture actual revised spec
   response as well as full source input. No product or compass criteria changed.
4. Definitive command:
   scratch/run_phase28i_sanitary_baseline.py --output scratch/report-orientation-canonical-proof-20261018 --family orientation.
   Unit13cases4FAIL9PASS5.31s/API4cases4FAIL20.23s,0errors/skips, exits1/1.
   All4fresh runtime orientation values now agree with requested canonical input;
   all4fail ONLY actual frontage/FRONT compass inconsistency180degrees.
5. Before/after1003-source freeze matched. Manifest SHA256
   e1f81258274782be6fbc56647d5efc7c5b9d002ab7e3bd06d156094cf2148834.
6. Independent auditor --base scratch/report-orientation-canonical-proof-20261018:
   exit0;17actual uncorrupted saved DXFs reopened, full API source hash/IDs and
   revised-spec-to-flat-runtime values verified; all12exact-owned API projects
   across3runs independently absent. Audit0 binds genuine RED, not correctness.
7. Ruff helper/unit/API/runner/auditor exit0. Not the full regression suite.

## Visual And Runtime Evidence

Definitive folder retains unit.log/api.log, JUnit, commands/exits/source-manifest,
actual DXFs, full fresh source-input.json, revised spec/readbacks and receipt.json.
Actual fresh north DXF's site and FRONT facade groups rendered separately to
actual-north-site.png and actual-north-front-elevation.png, visually inspected.
They are monochrome diagnostic modelspace group renders, not final paper sheets
or native AutoCAD output. They retain the other unresolved crowded labels,
duplicated road/setback text and roof/source gaps; those were not retouched.
Canonical Latest CAD house images remain unchanged. Actions uploads0, no
push/deploy/Cloud mutation or external reviewer use.

Five sensitivity cases alter isolated in-memory copies of actual generated DXF:
reverse actual north vector, wrong visible FRONT title, shifted wall, changed
road endpoint, wrong actual site number. All are rejected with specific error
IDs. Original saved outputs remain unmodified and are not published as fixes.

## Known Risks And Unverified Items

Current final package may apply a separate WCS transform; do not generalize these
contributor measurements to a new full/native package verdict without checking
its actual output. Survey/road-width authority, rotated/nonrectangular lot cases,
other road/side relations, source setbacks/access/vehicle routing, all emitted/
hidden facade/window coverage, roof support, business/prices/BOQ, full36baseline,
current complete regression and actual exact-SHA CI/Cloud remain OPEN. Human
actual CAD editing stays DEFERRED. No production repair before full baseline
gate or an explicit user sequencing change; no Goal/LOD350 completion claim.

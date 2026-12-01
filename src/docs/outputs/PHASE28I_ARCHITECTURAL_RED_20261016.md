# Phase28I - Actual Architectural CAD Contributor Baseline

## Task Identity

Artesia self-review; STOP protocol Phase2-3, Goal ACTIVE. Previous stair turn
was PROGRESS: real RED and complete33-row inventory were added. This continuation
adds executed architectural geometry evidence, not another unexecuted plan.
Canonical worktree D:/Linux_Work/SCAFFOLD_canvas_detail, dirty HEAD
299a94b6693ba2fc1a2620d8b5be5b0708818763. No engineering production repair.

## Authority References

AGENTS, active28I-PLAN/28-SPEC/28-CONTEXT, Goal pasted-text plan,
[root-cause protocol](PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md),
[pre-test RCA section4](PHASE28I_REPORT_SOURCE_RCA_20261016.md),
[all33issue coverage rows](PHASE28I_STAIR_RED_AND_ISSUE_COVERAGE_20261016.md),
CAD_DOCUMENT_SKILL_ROUTING, CodeGraph contributor context, CAD quality/live
acceptance and REVIEW_PACKET_CONTRACT. No external reviewers or subagents.

## Acceptance Contract

1. MUST R16-A201-4: actual rendered kitchen counter footprints must not occupy
   actual door operating sweeps. Inspect both opening owner and connected room.
2. MUST R16-A201-5/A202-2: derive dimension expectations independently from real
   boundary extrema; check dimension IDs, actual extension endpoints, measured
   length, visible cached block text, model override and unit/style consistency.
3. MUST: use real snapshot hydration/export mapping/contributors and real fresh
   API/DB source, preserve original inputs, re-open saved DXF bytes independently.
4. MUST: retain genuine RED and bounded green controls separately; no full-report,
   complete-export, native scale/readability or safety acceptance from this probe.

## Changed Files

- `src/backend/tests/helpers/report_architectural_cad.py`: real architecture
  snapshot loader/export mapper/contributors, independent Shapely intersections
  and DXF endpoint/display oracle. No replacement calculator or successful stub.
- `src/backend/tests/services/test_phase28i_report_architectural_source.py`:
  one actual-counter clearance case, two source-dimension controls, four reader
  sensitivity controls on isolated copies of actual output.
- `src/backend/tests/integration/test_phase28h_design_run_roundtrip.py`:
  three actual Brief/design/PostgreSQL/ExportService-input scenarios.
- `src/backend/requirements.txt`: pinned Shapely2.1.2 development oracle dependency;
  no runtime engineering behavior change. Installed actual Windows wheel, exit0.
- `scratch/audit_phase28i_architectural_baseline.py`: JUnit/log/source binding,
  ten re-opened serialized DXFs and independent exact-owned cleanup check.
- RCA/coverage/phase/Goal/vault docs: actual status only; original notes retained.

## Evidence Matrix

| Requirement | Level | Verification | Status / gap |
|---|---|---|---|
|1|MUST|Recorded real-input contributor1FAIL; new real API contributor1FAIL|ASSERTION_RED; source repair not started|
|2|MUST|Recorded floors1/2 and fresh API floors1/2 numeric/endpoint/display controls PASS|BOUNDED_CONTROL; paper/native ink and complete dim_source_map path resolution OPEN|
|3|MUST|Actual mapper/source identity; no input mutation; audit re-opens10DXFs and verifies hashes/dimensions/collisions|LOCAL_PARTIAL_ONLY; not a full export or native file-open gate|
|4|MUST|1FAIL6PASS source suite;1FAIL2PASS API suite;0errors/skips; both exit1|RED retained; no skip/mock/xfail/production fix/Cloud claim|

## RCA And Measured Results

`ArchitecturalDetailContributor.contribute` places the two kitchen counter
rectangles from room bounding box/margin/depth only. It accepts no opening,
door swept region or obstacle input. `DXFGenerator._draw_room` calls it without
those facts. `OpeningContributor.contribute` independently emits source-backed
threshold/leaf/ARC geometry. Correct room boundary containment does not ensure
the counter leaves a usable door operating zone.

Independent oracle uses actual emitted ARC paths, flattened to0.01mm, and
closed counter polygons in mm. The1mm2 overlap threshold removes numerical
noise only; it is not an approved installation clearance. No new door size,
counter size, room geometry or standard was invented to obtain the RED.

Recorded report source:

- Room50c3fd85-53cd-423d-af0a-15f133af9fab; opening
  e837c44e-d817-428c-8060-5266d1e8a337; actual door radius720mm.
- Counter rectangle[2310,4320]..[2760,6840]mm.
- Intersection170541.9268853505mm2, approximately0.170542m2.
- Actual DXF handles22F(counter)/1EF(door arc), preserved in collision JSON.

Fresh actual API run:

- Projectab704fb6-37f7-4f00-b26a-61a0607ccf14,
  specd77d9166-3cbe-4b13-9406-30689edede67,
  run93a54388-02df-48dc-ab90-fc2044523664.
- Room480d65e1-4deb-4dc7-be39-fa897d4dec3d; opening
  793a1b54-7a61-4164-a6a8-54cd881d7039; actual door radius900mm.
- Counter[240,6390]..[2760,6840]mm; intersection339826.61498573096mm2,
  approximately0.339827m2. Handles22B/1F8.
- Different opening/counter collision than the retained run. Do not represent
  these as identical geometry or assume the fresh run repaired the old one.

Opening selection currently uses UUID tie-breaks in `_door_candidate_key` and
entry-room ordering. That is a concrete determinism risk requiring its own
semantic-input/ID-variation reproduction. This continuation has NOT proved
UUIDs caused the historical-vs-fresh difference and does not claim that RCA.

Dimension controls check every generated room and overall dimension in the
partial source floor:14dimensions on floor1,12on floor2. Overall width10000mm,
length11580mm on floor1 and12080mm on floor2 agree with their own source extrema.
They must not be replaced with an unsupported common12500mm label. All cached
displayed numeric text and DIMENSION endpoints/measurements match, units are mm,
style dimscale50/dimlfac1. This is **not** proof of a true1:50 plotted viewport:
the partial modelspace probe has no paper layout. Complete source-path lineage,
dimension-chain composition, grid/glyph collision and native readability stay OPEN.

Four independent consumer controls reject changed actual block text, moved
extension endpoints, wrong DIMENSION text override and a deleted dimension.
Only isolated real-output copies are mutated; none are exported/published as
the application output. Actual unmodified files are the saved evidence.

## Verification Log

Cwd D:/Linux_Work/SCAFFOLD_canvas_detail, Python
scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8.

1. Initial diagnostic actual contributor module:1FAIL/2PASS,0errors/skips,
   exit1,4.40s. Original log scratch/report-architecture-first-20261016.log.
2. After adding four reader controls, freeze983source/test files and installed
   dependencies before the definitive runs. Manifest SHA256
   a5efd66cdd74c3d22d9286ba6444b5ee0a8e45fbf86f64574909361405a06f78.
3. Whole new source test module:7cases,1FAIL/6PASS,0errors/skips, exit1,7.80s.
4. Explicit actual API contributor node:3cases,1FAIL/2PASS,0errors/skips,
   exit1,17.61s. No other integration cases claimed run in this command.
5. Pre/post freeze verifier exit0:983files/dependencies unchanged.
6. Independent audit exit0: ten serialized actual DXFs reopened; original unit
   and API dimension/collision measurements still match. Exact3new owned API
   projects independently queried:0remaining. Audit PASS is not product PASS.
7. Ruff on both new helpers and changed test modules exit0. Critical PNG
   rendered directly from actual partial DXF with ezdxf/matplotlib and inspected;
   not AutoCAD/native output, not canonical Latest CAD evidence.

Unit PYTHONPATH=src/backend;src, SCAFFOLD_SKIP_DB_SEED=1. API uses actual production
migrations/seeds and owned local PostgreSQL port55439/database
scaffold_report_red_20261016; DATABASE_SSL=false, DEBUG=false. Local ephemeral
JWT keys are not production auth evidence. No core mock or browser interception.

Evidence root scratch/report-architecture-baseline-20261016/:
unit.log/xml, api.log/xml, source-manifest.json, receipt.json,
unit/*/partial-architecture-floor-*.dxf, source-map/readback/collision JSON,
api/*/architecture-source-readback.json and exact-owned resource records.
Commands: pytest the whole new services test module and the explicit
test_phase28i_report_actual_architectural_contributors integration node,
-q --tb=long --basetemp=<unit-or-api-directory> --junitxml=<unit-or-api.xml>.
Original assertion tracebacks remain in full, not replaced with summaries.

## Visual And Runtime Evidence

Partial diagnostic only, drawn by actual contributors; no stairs/roof/MEP/sheet
composition is claimed by this architectural probe. Do not replace the human
review's canonical whole-house Latest CAD snapshots with this partial file.

![Actual partial DXF diagnostic, not native or complete export](D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/report-architecture-baseline-20261016/unit/test_r16_a201_actual_counter_d0/partial-architecture-floor-1.png)

## Known Risks

Counter footprint/door operation is a real collision but does not establish
every appliance operating clearance or legal design adequacy. Partial probes
allow observation downstream of existing full-export routing failures; they
do not waive those failures or call a subset a completed package. Dimstyle
metadata and correct numbers cannot prove real plotted scale or legibility.

## Unverified Items

Full33baseline still incomplete. Roof hosts/support/sections, physical stair/
vehicle access, same-brief UUID invariance, electrical/sanitary routing/sizing,
all real documents/price quantities, exact historical sanitary hash and whole
regression/CI/Cloud/native/deploy remain OPEN. Human CAD editing DEFERRED.
No production repair, push/deploy or Goal/LOD350 completion claim.

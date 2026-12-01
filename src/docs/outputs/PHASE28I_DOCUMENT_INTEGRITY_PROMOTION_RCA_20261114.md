# Phase28I - Document Integrity And Historical Test Promotion

## Current Execution

### BB02 Horizontal eave seat footprint and replay — 2026-11-26

The horizontal-seat framing profile replaces the member-ID choice for
new Runs that select it. It checks the eave bottom against the actual
head elevation and clips the beam footprint after declared start/end
cuts to the actual column rectangle. The area is the union of all
participating coplanar eave segments at that node. The primary anchor
is selected by greatest contact area, then by axis geometry for equal
areas. The footprint lists its members and its geometric centroid.
Version 2 bearing readback independently rebuilds both the anchor and
the footprint from frozen geometry and cuts. Version 1 remains
available to replay existing frozen Runs.

An analytical corner has 10,000 mm² before cutting and 6,000 mm² after
a 40 mm setback. A 100 mm setback removes the footprint and rejects the
proposal. An altered area in the saved record is rejected. The actual
original two-storey geometry with only the new mode enabled gives
20,000 mm² on each of four heads across two eave segments per head.
Node reactions and existing contact demand vectors are identical in
that symmetric case. See scratch/phase28i-original-batch-b-seat-product-readback.json.
The prior 10,000 mm² figure came from one eave segment per head.

The footprint is gross geometry. The result does not establish effective
bearing area, stress distribution, anchors, hardware, sectional overlaps
or connection strength. Global force/moment demand retains the existing
axis-seat reference; the new centroid is a separately identified geometric
result. The assemblies and engineering gaps remain visible. New CAD/A7
report the same gross footprint figures, traceable to the frozen Run.

The local API generated a CAD ZIP and a two-page A7 PDF. A cold read
replayed the four seats from the ZIP and audited the five DXFs with
zero errors or fixes. Both files print `EAVE SEATS 4 | MIN GROSS
OVERLAP 20000 MM2`. The CAD note fits on A-301 at 1:150 with 3 mm paper
text. Both A7 pages were rendered and visually checked. The notes on
page two are readable and the preliminary status is visible on both
pages. Evidence is in
`scratch/phase28i-horizontal-seat-downloads/test_actual_new_run_freezes_we0/`.
Unit suite 140 PASS. Combined actual API, A6 and original Batch B run
3 PASS and 2 FAIL on one verified 1,358-file source freeze. The four
original elevations still emit `ELEVATION_ROOF_SOURCE_GAP` and the roof
plan emits `ROOF_STRUCTURE_NEEDS_DATA`. No production deployment or
Redis operation occurred.

### BB02 Three-dimensional section envelope fit — 2026-11-26

The structural source contract previously checked member axes but had
no way to compare the physical space occupied by the member sections.
A declared cut schedule now replays 3D rectangular envelopes with the
frozen width, depth, global-Z-up orientation and longitudinal start
and end cuts. It requires the exact inventory and rejects invalid or
fully consuming cuts. An oriented-box separating-axis check compares
every potentially intersecting member pair, including pairs without a
shared analytical endpoint. [Gottschalk et al., OBBTree](https://techreports.cs.unc.edu/papers/96-013.pdf)

The original Batch B replay has 252 overlapping pairs with untrimmed
envelopes. 82 lack a shared analytical endpoint. The largest categories
are 100 purlin/rafter, 60 eave beam/rafter and 36 rafter/tie pairs. A
sensitivity with purlin end cuts up to 100 mm leaves 132 pairs. This
shows that changing only purlin ends does not resolve the framing
arrangement. Rectangular bounds are conservative and do not substitute
for fabrication geometry. See scratch/phase28i-original-batch-b-body-fit.json.

The exact analytical perpendicular case has 50 mm overlap before the
declared cut and face contact after a 50 mm cut. Disjoint bodies at a
different elevation remain clear. An independent linear optimization
confirmed the overlap verdict for 200 arbitrarily oriented pairs, 110
intersecting and 90 separated. In the source-bound member search, a
candidate meeting strength and displacement criteria was rejected solely
for its declared body overlap. See the independent-proof and search
readback receipts under scratch/phase28i-section-fit-*.

The fit result is part of the Run report and independent saved CAD
recomputation. CAD and A7 render the same pair count when the fit
source is present. Absence of this optional declaration retains earlier
report replay. The envelope test establishes neither connector fit nor
load transfer across cut gaps. Fabrication members, joining parts, column
contact and connection behavior still need coordinated source geometry.

The same original fixture exposed a bearing selection issue. At each
shared point the draft selects the lexicographically first member ID
and subtracts half the section depth vertically. Two of its four seat
records selected 30-degree rafters. At the end station, the projected
vertical half-depth of the rafter is 86.603 mm versus the declared
100 mm. A separate source-driven screen of horizontal eave bottoms at
the actual column-head level found 10,000 mm² of rectangular projected
overlap per head. Rebinding the off-model copy to the horizontal
candidates preserved all solved node reactions and contact demands.
This is gross rectangular contact before cuts and hardware checks.
The existing frozen profile and original tests retain their original
source. See scratch/phase28i-original-batch-b-seat-role.json and
scratch/phase28i-original-batch-b-horizontal-seat-screen.json.

Final actual local API/A6 invocation returned 3 PASS and the two
original Batch B failures in 148.29 seconds. The final unit receipt
records 139 PASS. Ruff and Mypy passed and 1358 source/dependency
inputs verified unchanged. Independent downloaded CAD report replay
found 292 envelope overlaps in the separate 135-member API calibration.
All five DXFs audited clean and both A7 pages were visually inspected.
The matched CAD/A7 counts are intact. The 1:150 CAD note fits at 3 mm.
No deploy or production Redis operation.

### BB02 Directional rotation capacity at released ends — 2026-11-26

The optional release rating now compares the solved member tangent with
the rotation of the same joint in the member's local axes. It preserves
the signed relative demand and separate positive and negative radian
limits for each released axis. Each load combination records the
controlling utilization. Candidate selection rejects a declared limit
shortfall. Existing frozen releases with no rating remain replayable.

SCI P358 section 1.2 calls for nominally pinned joints to accommodate
the rotation produced by design loads. This implementation checks an
explicitly supplied directional capacity. The attachment geometry,
retained stiffness, force transfer and applicability of the capacity
still require physical source evidence. [SCI P358](https://steelconstruction.info/upload/Wiki-Files/a/a9/SCI_P358.pdf)

The analytic beam verified the sign on both bending axes and under
gravity/uplift reversal, including 1.00 and 1.50 mrad about local z
and 8.00 mrad about local y. A separate member search rejected the
original lightest selection solely for its declared rotation shortfall,
with both member strength and displacement utilizations below 1.0.
See scratch/phase28i-end-rotation-search-readback.json.

The original Batch B 50-end purlin release sensitivity shows relative
gravity rotation of +3.12 and -7.44 mrad at the extremes, and +1.37 and
-0.57 mrad under uplift. The governing gravity negative is at the
start of member 7441dc57-9151-56d9-b746-6cdd53ee6e99, where member
rotation is -11.01 mrad and joint rotation is -3.57 mrad. These are
load demands under the analytical release hypothesis. See
scratch/phase28i-original-batch-b-rotation-sensitivity.json.

The first actual API export rejected the added fourth note line because
it exceeded the existing 55 mm lower note zone. The connection block
now uses the same measured viewport fit as other structured roof
reports when it exceeds that zone, preserving 3 mm plotted text.
The rotated-joint report uses the same numerical note in the A7 PDF,
DXF and saved-model oracle. A separate rotation-only CAD control
independently recovered 1.5 / 0.5 mrad and its shortfall.

Final fit API invocation 3 PASS / two original Batch B failures in
149.29 seconds. The initial pre-fit calculation suite had 138 PASS.
Focused final fit and saved-source controls had 22 PASS. Ruff passed on
nine paths and Mypy on five. The final 1357 source/dependency records
verified unchanged. Independent CAD readback recovered 4.73648 / 2 mrad
with a 3 mm note inside the 1:150 viewport. All five DXFs audit clean.
Both A7 pages open and were visually inspected. The new number appears
once, equal to the CAD and calculation. Full end assemblies and
supporting source remain open. No deployment or Redis operation.

### BB02 Declared physical-end bending releases — 2026-11-26

The solver previously treated all coincident member axes as rigid joints.
A new frame source may release local y and/or z bending at an explicitly
referenced member end. The declaration binds the roof, member ID, start or
end, exact frozen XYZ and detail reference. PyNite receives only the
requested release. The report checks released moments against the solved
end actions. An unsupported mechanism causes a solver error. Original
rigid and frozen legacy sources retain their original interpretation.

A 2 m analytical beam developed 0.667 kN·m maximum bending and 0.125 mm
midspan deflection with both ends fixed, versus 1.000 kN·m and 0.625 mm
when the relevant end rotations were released. Both released end moments
recomputed to zero under gravity and uplift. The source is preserved
through sorted JSON and altered end coordinates, unsupported axes and
edited frozen results are rejected. [PyNite member releases](https://pynite.readthedocs.io/en/latest/member.html)

A separate sensitivity run reused the original 77-member Batch B
geometry and loads. Releasing local-z bending at 50 purlin ends changed
maximum local-depth displacement from 16.04 to 37.03 mm and maximum
column-head moment from 32.87 to 37.17 kN·m. Releasing the same axis at
all 154 ends produced a singular stiffness matrix. This establishes the
effect of the assumed restraint. A physical fit, load transfer and
rotation capacity basis are still required before selecting a connection.
The original Batch B inputs retain their existing restraints and
assertions. Evidence is in scratch/phase28i-original-batch-b-release-sensitivity.json.

The final API/A6/original Batch B invocation returned 3 PASS and the two
original Batch B failures in 155.26 seconds. Unit verification returned
137 PASS, Ruff passed on four changed modules, and Mypy passed on both
calculators. Verified 1357 frozen source/dependency records. The local
API case preserved the first Run and editable roof. The independently
reopened CAD confirmed a local-y release at the actual member start and
zero end moment. Five DXFs audited clean and both A7 pages were visually
inspected. The weld warning still reflected the changed action at 42.042
utilization. See the declared member-end releases section in
[the handoff](PHASE28I_HANDOFF_20261125_BATCH_B_A6.md).

### BB02 Original Batch B joint and bearing inventory — 2026-11-26

Rebuilt the original positive Batch B source and calculated its current
frame from the real fixture geometry. It contains 77 members, 42 rigid
axis nodes, 154 member ends and four bearing columns. All four bearings
have declared vertical ratings. None has a six-action contact envelope.
No member end has a supplied connection detail. The replay inventory in
scratch/phase28i-original-batch-b-joint-inventory.json distinguishes seven
node role patterns. Four nodes at actual column heads each join two eave
beam ends, two rafter ends and one tie end. A connection inventory needs
to describe that physical arrangement and transfer at the column, as well
as the different interior/ridge/eave assemblies. The original tests and
sources were not edited to create this inventory.

### BB02 Delivered Member Search Source — 2026-11-26

The actual API download now includes the frozen source and recomputes all
candidates independently after opening the ZIP. The initial sorted JSON
export changed floating-point factor summation order. New search input uses
canonical factor ordering and legacy search keeps the previous source order.
The drawing proof holds both the selection-content digest and exact export
lineage. Final combined run 4 PASS / original Batch B 2 FAIL, and 134 unit
PASS, with 1357 tested source/dependency inputs verified unchanged. Five
DXFs audited clean and both A7 pages opened, rendered and were inspected.
Read [the completed delivery packet](PHASE28I_MEMBER_SEARCH_DELIVERY_REVIEW_PACKET_20261126.md).

The downloaded eight-column calibration has 80 rafters, 63 purlins, 18
eave beams and 10 ties. It has 90 shared axis nodes joining different member
roles. The elastic model still makes these nodes rigid by assumption.
The next joint source must establish how the members fit, what actions can
transfer there and whether the modeled restraint matches the physical detail.
See joint-topology-readback.json beside the downloaded CAD ZIP.

Original acceptance contract follows.

AR5 currently drops the complete member-search record from downloaded CAD.
Keep the actual frozen Run unchanged. At export, bind each derived roof to
its frozen framing basis hash, include the immutable architecture snapshot
and exact export lineage in a separately hashed ZIP proof, and require that
proof when its source binding is present. The saved-file reader must rerun
the complete candidate search from that snapshot and compare every actual
delivered roof, selected frame source/result, floor elevation and column
geometry with its recomputed source. Rehashing a changed winner, rejected
candidate, source support, member inventory, proof or lineage must fail.
Legacy non-search exports stay compatible. Missing joint/bearing evidence,
all engineering warnings and the two original Batch B assertions remain.
Verify real API CAD/A7 downloads and A6 on the changed source before recording
this delivery dependency closed. Whole roof/release/Goal remain OPEN.

### BB02 Bounded Candidate Member Search — 2026-11-26

Implemented the optional AR3 search described below. Final three separate
local receipts total120PASS/originalBatchB2FAIL, with A6 twice and actual
new-run CAD/A7. Seven changed source/test/CI hashes verified unchanged.
Local selector117PASS, Ruff5/Mypy2PASS. Real four-support source correctly
exhausts the family on member bounds. Eight explicit calibration columns
allow selection of the published rotated RHS, preserving the old Run and
editable roof. Five downloaded DXFs audit clean and both A7 pages inspected.
The171member positive still has342missing connection end details. Its full
search record remains in Run/calculation and separate JSON, not CAD proof.
Complete joint/restraint/default support/profile/AR1–AR5 evidence remains
OPEN. No hostedCI/deploy/live/item3, Redis unchanged. Read
[the current packet](PHASE28I_MEMBER_SEARCH_REVIEW_PACKET_20261126.md).

Original implementation contract follows.

AR3 started with a fixed seed section. Implement an optional source-bound
search declaration with at most eight complete single-candidate profiles,
explicit strength/serviceability combinations and a sourced displacement
limit. Rebuild each candidate through the existing real geometry and frame
solver, including that candidate's actual net-area self-weight. Select the
minimum self-weight candidate meeting the declared existing member bounds,
with deterministic profile-ID tie breaking. Missing methods, failed bounds,
unstable/invalid geometry and exhausted candidates must remain explicit.
The selected single-profile declaration stays compatible with current
consumers; freeze the full search input and every outcome and independently
replay selection on reload. Do not reuse a previous candidate's reactions
or pick the largest on exhaustion. Member screening does not authenticate
joint/restraint applicability or resolve the aggregate structural warning.

Acceptance requires independent weight/reaction checks, a lighter rejected
candidate and valid selected candidate, exhaustion, deterministic ordering,
tampered search/result rejection, unchanged parent/old snapshots and a real
new-run API/download replay with A6. This is part of the original AR3 work.
Original Batch B assertions remain intact and required before deployment.

### BB02 Geometric Weld Components And Native Readback — 2026-11-26

Latest combined local receipt
`scratch/phase28i-weld-warning-final-api-a6.xml` records 69 PASS / the original
2 Batch B FAIL, zero errors/skips, 213.240 seconds. A6 both variants and the
real two-new-run CAD/A7 download case pass. Original positive inputs still
lack complete roof structural evidence and their final assertions remain
unchanged. Release 1 and Goal remain OPEN.

Declared flat-face fillet-weld groups now use actual member-end forces and
moments with source-bound effective geometry, material references and
per-case stress/resistance checks. Shared CAD/A7 notes expose the same
deliberate calibration SHORTFALL, utilization 43.61 and 269 missing end
details. Parent wall/plate resistance, joint stiffness, actual restraints,
automatic candidate selection and remaining AR1–AR5 sources remain open.
No aggregate structural warning or capacity approval is removed.

AutoCAD 2026 opened/audited the downloaded A-ARCH, saved/reopened/audited
DWG with zero errors/fixes and plotted eight architecture layouts. A-301
native notes match CAD/A7 exactly. The roof paper size at 1:200 differs
from its expected 33.5 x 74.5 mm by less than 0.01 mm per dimension.
This is local architecture-subset native proof. Required hosted CI,
deployment, original-URL acceptance, full native and item 3 remain pending.
Production Redis was not used or changed. Self-review only, no new gallery.

Read [the component review packet](PHASE28I_WELD_COMPONENT_REVIEW_PACKET_20261126.md)
and [durable handoff](PHASE28I_HANDOFF_20261125_BATCH_B_A6.md) for exact files,
source assumptions, output hashes and the current next dependencies.

### BB02 Upper Transfer Source Inventory - 2026-11-25

The recorded two-storey new-run fixture
tests/fixtures/phase28i_floor_plate_actual_new_run_20261106.json contains four
ground columns, four footings, zero upper columns and zero grade beams.
The current architecture snapshot maps grade beams with plan endpoints,
section and source status; those records do not define an upper transfer
beam or vertical contacts. The generic structural_elements table carries
type, room/floor ownership, catalog and count, without the geometry and
contacts needed for this check. No such member is present on the recorded
route. No database migration is authorized by this finding.

The actual API retry with four supplied upper columns proves frozen bearing
identity through CAD/A7. The unmodified run has zero out of four complete
lower column footprints covered by the verified upper net floor. The only
screened seat is on a span that leaves that floor region. Accordingly,
derive the upper load path only from an explicit geometry-bound candidate
with verified end connections and clearance, then calculate and record
its effects. The existing grade-beam collection cannot supply that proof.

Separate drainage evidence now survives the downloaded ZIP: both lateral
routes have observed minimum grade 0.02 against a declared 0.01, with the
basis, run ID and scorecard SHA-256 checked. The 0.03 requirement is rejected
by the local API for the same geometry. These are analytic fixture inputs.
Receipts: scratch/phase28i-workspace-upper-footprint-diagnostic.xml,
scratch/phase28i-workspace-drainage-slope-api.xml, and
scratch/phase28i-workspace-download-slope-proof-final.xml.

### Release 1 Same-Source Local Gate Replay - 2026-11-25

After the multi-plane report fitter change, one local invocation ran actual
connected-drainage API CAD/A7 download, A6 PDF/CAD replay on two frozen
downloaded sources, and the three scoped Batch B checks. Result: 4 PASS,
2 FAIL, 58 deselected, 145.16 s. Only the original Batch B positive gates
failed. All four elevations retained unresolved roof source status, and
ROOF-PLAN retained both engineering gaps. The paired-PDF gate still stops
before it can assess the missing PDF. Release 1 is not eligible to deploy.
Receipt: scratch/phase28i-workspace-release1-source-check.xml.

### BB02 Connected Drainage A-301 Side Report - 2026-11-25

A single-plane A-301 keeps the existing below-plan report when it fits.
On overflow, the fitter tries the capacity report to the right of all
other model ink, using the same 3 mm text and padded viewport capacity.
It accepts the move only when measured bounds fit and the report is
separate from other ink. Multiple planes and larger overflow still require
a continuation design.

Actual connected-drainage API replay generated and downloaded both CAD and
A7 after this fix (1 PASS, 136.09 s). Cold DXF readback found A-301 scale
1:150, all 18 report lines, 3 mm paper text and 3 mm separation from
adjacent model ink. A7 retained the declared lateral lengths and end
levels. Receipt: scratch/phase28i-workspace-physical-drainage-fit.xml.
Original Batch B gates, native and deployed acceptance remain open.

### BB02 Connected Drainage A-301 Export RED - 2026-11-25

The real API integration now includes a separate declared physical-drainage
case. New-run creation succeeds and the snapshot retains both graded gutters,
vertical drops, laterals, connected receivers and ratings. CAD export fails at
A-301 before the PDF checks. The measured sheet envelope at the fitting
limit is 140055 x 112625 model mm, against 400 x 202 usable paper mm with
maximum permitted scale 1:500. The capacity MTEXT shares the ruled roof note
band at 3 paper mm. The current fitter removes the note-band height limit
for that report but the final A3 viewport still rejects the total extent.
Add a bounded report layout/continuation that retains every declared row
and the roof scale and validate delivered CAD/A7 from the same run.
Receipt: scratch/phase28i-workspace-physical-drainage-red.xml (1 FAIL, 1 PASS,
2 deselected). The control passes invalid framing clearance rejection.
No product, native, deployed or original Batch B acceptance is implied.

### BB02 Explicit Upper Bearings Through CAD and A7 - 2026-11-25

Local API/PostgreSQL replay first rejected a new two-floor run without upper
column heads (409). It retained a failed audit run and no calculation, BOQ
or artifact outputs. Retrying with four declared upper columns produced a
new run. The downloaded CAD archive matches its bearing inventory and A-301
contains the complete member ID set. The A7 downloaded from that same run
matches the CAD member and bearing counts, retains the two structural
disclosures, and prints each checked note once at 2.5 mm or higher with no
text overlap or page clipping. 1 PASS / 2 deselected, 114.93 s.
Receipt: scratch/phase28i-workspace-upper-cad-a7.xml. This is explicit
support geometry. Automatic support/load transfer, capacity, the original
two Batch B gates and live deployment remain open.

### Batch B Frozen Roof Disclosures

ROOF-PLAN now emits each of the two engineering disclosures independently
from the union of frozen plane gap codes and validated geometry gap codes,
matching A7's inputs. The archive scorecard independently reads both sources
when checking visible plan disclosures. Elevations still read plane gaps.
This change does not resolve or remove either upstream engineering gap.

Acceptance for this change: preserve visible source-bound markers for
incomplete input and keep both original Batch B final assertions. After the
change, eligibility controls passed 2 cases and section/elevation gap tests
passed 7 cases. Isolated PostgreSQL Batch B replay: 1 control passed, 2 original
positive tests failed (22.21 s) on the same four elevations and ROOF-PLAN.
Receipt: scratch/phase28i-workspace-batchb-frozen-gaps.xml.
Required CI, deployment, and native/live verification remain open.

### Batch B Fixture Contract Recheck

Both original positive assertions use `_make_auxiliary_input` in
`test_batch_b_source_dims.py`. The fixture explicitly declares facade and roof
plan inputs, not roof engineering. Its own plan-only assertion requires a
semantic FAIL without hydraulic/structural evidence. The two positive gates
nevertheless require local PASS with that same input; the paired-PDF gate
fails at the local verdict before reaching its `NEEDS_EVIDENCE` assertion.
The separate elevation PDF pairing check passed, but is not either gate.

Keep the plan-only negative case and both positive acceptance assertions.
For a valid positive case, use independently checked source-complete input
for the same ZIP in both gates and remove only its paired PDF in the second
test. Separately prove that the real new-run API can produce and read back
the required roof source; a source-complete test input alone does not prove
that product path or authorize deployment.

Production dependency: `_draw_solved_roof_plane` in
`dxf_architectural_views.py` emits `ROOF_DRAINAGE_NEEDS_DATA` and
`ROOF_STRUCTURE_NEEDS_DATA` unconditionally, even after the source geometry
and drainage are rendered. Elevations instead read `properties.gaps` via
`_draw_roof_source_gaps`; A7 unions `roof.gaps` and the solver's gaps.
Consequently supplying evidence to a positive fixture alone is insufficient.
The correction must resolve each discipline from validated frozen source
before export, and let CAD, A7, and scorecards consume the same per-plane
result. Preserve warnings for plan-only geometry, unapproved framing,
incomplete hydraulics, and stale or invalid evidence. Prove that clearing
one validated discipline cannot clear the other. Do not substitute a source
status string or the presence of a layout for that validation.

### BB02 Eave Drainage Draft Through Local API - 2026-11-24

The new-run spec field `roof.eave_drainage_draft` is a map keyed by the
actual frozen roof-plane ID. The plan-only form maps each actual face ID
to `[[x_mm, y_mm], diameter_mm]`. The rated form is
`scaffold.roof_eave_drainage_draft/1`, with separate `outlets` and
`hydraulics` maps. Hydraulics requires a rainfall intensity in mm/h,
runoff coefficient, basis reference, and an explicit rating/reference for
each `DP-<face_id>`; conveyance ratings are optional. The system derives
hash bindings from the new layout, not from the declaration. The plan method
requires exactly one source eave per face and does not solve split or
ambiguous catchments. Old or protected roof geometry is not replaced.

New source is recorded in `roof_drainage_draft_basis`. Readback recomputes
the new layout and hydraulic source using actual XYZ boundary records before
upstream framing/storey replay. Ratings remain declarations. Multiple
terminal runs feeding the same receiver are summed, and an unrated receiver
does not receive a capacity verdict. A rated receiver is shown in CAD and
A7 and its declared source appears in the ZIP scorecard.

Local PostgreSQL/API proof: `test_phase28i_roof_framing_delivery.py` 2 PASS,
139.57 s. The same-run DXF and A7 were downloaded and read independently:
the hydraulic shortfalls printed consistently, and the A7 outline, gutter
and outlet vectors agreed with its advertised scale. The capacity text
was at least 2.5 paper mm, bounded and non-overlapping under the test
tolerance. The 1 L/min rating was deliberately an analytic test input, not a
product selection or a site value. The other case rejected invalid framing
clearance. This is not exact-SHA hosted/native/live proof.

Keep AR4 and the original two Batch B gates open. This path does not supply
a site rainfall basis, engineered gutter slope/overflow and fixing, physical
discharge runs or a verified installed receiving system. Do not remove the
drainage/structure gap labels, and do not infer frame capacity from this test.

### BB02 Upper Support Geometry Diagnostic - 2026-11-24

Recomputed the verified net upper floor polygon from recorded API fixture
`phase28i_floor_plate_actual_new_run_20261106.json`. Intersected each actual
ground column's full section footprint with that polygon, not just its centre
and not the gross bounding box. For C-A1, C-A2, C-B1 and C-B2 the out-of-floor
areas are respectively 0.015, 0.040, 0.040 and 0.040 m2. None of the four
existing column footprints is fully covered in this recorded case.

Do not implement upper supports as unconditional vertical copies of ground
columns. A direct continuation candidate must pass the approved footprint
rule; otherwise model and verify a real load-transfer alternative or report
that the candidate cannot be derived. This diagnostic is not a capacity
calculation, a new API run, or proof for other project snapshots. Gates remain
open. No drawing or engineering-source warnings were changed.

Transfer-path reconnaissance on the same snapshot: intersected the six
straight ground-column centreline spans with the verified upper net floor.
Total / in-floor lengths in metres: A1-A2 13.9000 / 9.4250;
A1-B1 5.8000 / 2.8750; A1-B2 15.0615 / 10.0501;
A2-B1 15.0615 / 6.1072; A2-B2 5.8000 / 0.0000;
B1-B2 13.9000 / 3.6500. These are summed line overlaps, not continuous
bearing lengths or feasible beam spans. The zero-overlap pair cannot host an
in-floor support on its centreline. For nonzero pairs, a candidate still
needs full section coverage, a continuous path with verified end contacts,
wall/opening/stair clearance, and engineer-reviewed demands and capacities.
No source transfer beam was present; no member was synthesized or certified.

Latest working-tree gate recheck: both original Batch B positives still
FAIL (26.45 s) against the isolated local PostgreSQL test database. The
first invocation lacked that database override and stopped in fixture setup
with connection refused; do not count it as a product verdict. The actual
rerun rejected ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST and ROOF-PLAN.
The focused candidate checks do not run in the export path and cannot
resolve these gates. They now reject the A1-B2 trial point because it
overlaps an existing door, leaving one tested point on A2-B1. This remains
geometry screening only. Release 1 is not ready to deploy.

Decoded fresh Batch B ZIP scorecards from the manifest proof path:
all five rejected sheets fail the same criterion, `no_unresolved_source_markers`.
The four elevations each carry `ELEVATION_ROOF_SOURCE_GAP` with entity status
`needs_engineer_input`. ROOF-PLAN carries both `ROOF_DRAINAGE_NEEDS_DATA` and
`ROOF_STRUCTURE_NEEDS_DATA`. No other criteria failed on these five scorecards
in this probe. This isolates the current fixture failure to source readiness,
not missing paired PDF or an annotation-size/scale criterion. Keep the
markers until both corresponding sources are present and independently checked.

### BB02 Automatic Framing Geometry RCA - 2026-11-24

Current execution: final SAME selected158-case scope now156PASS/2original
BatchBFAIL271.82s,0ERROR/SKIP. The four raw positives and new actual CAD/WCS
test are repaired; no original assertion was removed. Original two source
gates remain OPEN on four elevations and roof plan. Receipt:
`scratch/phase28i-roof-framing-recovery.xml` and matching full log. Final
freeze `scratch/phase28i-roof-framing-recovery-freeze.json`,1349 files/deps/
HEAD unchanged through tests,cold readback and CI-selector verification;
SHA256 bebc52934203cb1fd3100bdc6e0c4d1633573e5c65adffeca32ad8b148d41d62.
Freeze ENDED before the following documentation/graph updates. Worktree
remains dirty/uncommitted; base HEAD is NOT an exact-SHA deployed proof.

Implemented `roof_framing_draft.propose_roof_framing` and independent saved
snapshot readback, NEW `roof.framing_draft` -> design_runs -> snapshot ->
calculation quantities/visible warnings -> unchanged source CAD adapters.
Explicit UNAPPROVED geometric profile only, not a default selected structural
standard/grade. Actual frozen faces/owning-floor column heads define gable
rafters,purlins,eave beams and ties, shared endpoints at intersections,
actual seat/bearing IDs and measured candidate solid-rectangular quantities.
Purlin spacing is measured on slope, not plan. Candidate volume is NOT a
C/Z/open-section material volume or approved BOQ item. Bound256members;
no invisible support,column extension,roof movement or raw-gap deletion.

Real one-floor2bed1bath10x20m calibration via Brief/DB/run/export/download:
135actual members,4actual column-head bearings,238.84105645638954m total
candidate length and2.3884105645638954m3 candidate solid volume. Every source
ID/XY endpoint checked against actual WCS contract to1e-6mm. Same run's
architecture calculation has identical basis/quantities and public warning;
editable parent roof remains unchanged. Invalid clearance returns409 with
explicit NEEDS_ENGINEER_INPUT/roof path, not opaque500. This scenario is
NOT the required two-floor default automatic support/section design.

Evidence and acceptance status:
- FG1 LOCAL:independent35-member analytic grid,axis swap,overhang,declared
  collinear cover,real connected frame equilibrium and exact bearings.
- FG2 LOCAL:missing/wrong-floor/duplicate/interior/unequal head/protected/
  frozen/geometry-bound/nonrectangular/dense/malformed sources reject.
  Automatic roof-level support proposal and applicable design profile OPEN.
- FG3 LOCAL:seven frozen corruption/rehash variants reject; profile hash
  also binds member inventory. Old inputs unchanged. This is saved snapshot
  reconstruction, not a certification of arbitrary externally edited CAD.
- FG4 LOCAL:actual one-floor API plus prior explicit two-floor frame/A6/A7
  regression pass; actual new-run snapshot/restore/calculation and combined
  two-level surface/framing reader tested. Profile/material/load/connection/
  drainage selection and default two-floor automatic design remain OPEN.
- FG5 PARTIAL:whole framing and paper-height modules in CAD lane,whole real
  API module in API lane. `scratch/phase28i-roof-framing-ci.xml`:116LOCALPASS
  23.61s,not hostedCI. Original2gates/full/native/Ref80/exact-SHA Cloud OPEN.

Genuine REDs retained compactly in scratch:framing-red24FAIL;handoff-red2;
reader-red2;disclosure-red1;conflict-red1(real500);declared-red2;
section-gap-paper-red5FAIL/4controls;framing-ci-red and section-gap-ci-red.
The first API setup used contradictory50sq.wah12x16m and correctly got a
clarification; fixed to coherent50sq.wah10x20m. Later test wrongly expected
an `assumptions` response key absent from DesignRunResponse; corrected to
real calculation warnings. Neither setup/oracle error is engineering RED.

Cold actual saved model/member/bearing readback and prior frame report
recompute pass in fresh process;11actual DXFs(5new+6baseline)0audit errors/
fixes. `scratch/phase28i-roof-framing-cold.log`. Actual baseline sections.pdf
and roof.pdf both veraPDF2b compliant (`phase28i-roof-framing-pdfa.xml`).
Scoped Ruff4new files/mypy7production files PASS. Read-only owned-cohort
audits:both terminal full-run cohorts3projects each absent,including their
runs/specs/floors/rooms. No production DB/cloud/Redis mutation.

Offline A-301 inspection uses actual packaged CTB and repo Sarabun-Regular
font; initial generic renderer cache lacked this font and drew boxes,so that
attempt was NOT glyph evidence. Only process-local actual font loading fixed
the inspector,no system font edit. Offline image is NOT native acceptance,
Ref80,engineering approval or a new published vault gallery. No hostedCI,
push/deploy,Cloud/live or reviewer/subagent service in this work.

Next required dependency is AR1 applicable profile plus AR2 actual upper-floor
support/load path proposal,not another test waiver:current
`brief_materialization._ensure_foundation_sources` column source explicitly
uses first_floor only. Any NEW draft continuation must persist visible upper
supports and coordinated lower reactions/quantities; do not reuse ground-head
beams as a complete two-floor roof. AR3capacity/load combinations and AR4
drainage/edge assemblies/readiness still block original two gates and first
deployment/item3. Goal remains ACTIVE,not complete or blocked.

First frozen surrounding execution:151PASS/7FAIL277.30s,1349 source/dependency/
HEAD records unchanged, manifest647e379c8b164dc45c6588899c9643be552e9e7c2b86356374e3e91c4318ce83.
Receipt `scratch/phase28i-roof-framing-final.xml`; freeze ENDED before repair.
Two original Batch B failures remain. Four raw section positives exposed the
earlier provisional rail fit reducing original150mm text to125mm at50 before
any package viewport existed. Keep raw verifier150mm, and fit RAW sections
with the original minimum while composed pages still use actual2.5paper mm.
The fifth failure is the NEW API test oracle comparing source-local XY with
WCS-rotated CAD and using Vec3.xy as a two-item tuple. Correct the independent
expected rotation from the real package coordinate contract, assert every
WCS tag/inventory and check each coordinate to1e-6mm. No geometry/scale or
original product assertion changed to conceal this oracle error.

Combined source testing also caught rectangle classification by vertex count:
actual declared/storey rectangle rings may retain collinear/ridge vertices.
Two genuine REDs before using the existing Shapely exact-cover equality to
test rectangle shape. Concave/notched inputs remain unsupported; no bbox
replacement. The independent two-level calibration first lacked a parcel
and had wall protrusions outside its proposed rectangular footprint; those
setup errors were corrected explicitly, not treated as product RED/PASS.

Actual first framed single-floor API ZIP exposed a separate paper-unit root:
`cad_truth_gate._verify_section_joinery` requires note model height >=150mm,
while the existing final rail fits text at 2.5 PAPER mm. The actual A-501
1:50 note is 125 model mm, visibly/source bound, but rejected. Conversely a
150mm note at 1:150 would be only 1 paper mm and incorrectly pass this check.
Repair the verifier to measure the actual owning viewport ratio and retain
the existing 2.5mm paper minimum; do NOT enlarge/reduce drawings or relax
unknown/hidden/missing layout checks. Raw uncomposed section contract retains
its existing 150mm model-space minimum. Add real generated section positive
and undersize/changed-viewport negative REDs before repair. No project-ID
branch, cached verdict override or assertion removed.

The demand adapter still consumes a manually enumerated member inventory.
`architecture_snapshot.build_architecture_geometry_snapshot` has no automatic
framing consumer and `design_runs` forwards only roof storey surfaces. Source
columns belong to specific floors; the recorded historical two-floor fixture
has four GROUND-floor columns, not four roof-level supports. Do not mistake a
beam at their heads for a complete top-roof structure or extend columns silently.

Next dependency: `calculators/roof_framing_draft.py`, invoked during NEW snapshot
construction from an explicit geometric candidate profile in `roof.framing_draft`.
It must derive a connected rectangular gable framing grid from frozen faces and
actual owning-floor column heads; split all frame/purlin/support intersections
into shared endpoints, use source sections as UNAPPROVED candidates, and store
actual bearing IDs and measured lengths/volumes. No profile capacity/standard
selection is inferred from graphic hatch or numeric spacing. This is AR2
geometry toward the required automatic design pipeline, NOT an alternative
completion criterion or permission to waive AR1/AR3-AR7.

Acceptance before any production repair:
- FG1: deterministic source-derived framing, exact bearings at every actual
  support, connected endpoints and no duplicate/overlapping member axes.
- FG2: explicit positive candidate dimensions/spacing/clearance, exact source
  owner/floor, roof clearance, supported rectangular gable topology and bounded
  inventory. Missing/wrong-level/interior/ambiguous supports reject atomically;
  no invisible support, roof/column movement, scale or warning change.
- FG3: unchanged old input and protected/previously frozen sources. Saved
  framing recomputes from its parent roof and CURRENT frozen supports/profile;
  rehashing a corrupted output does not make it acceptable.
- FG4: actual new-run snapshot/load/export path retains the same layout,
  bearings and quantities. Interactions with storey surface derivation must be
  explicitly validated, not excluded broadly from hashes/comparison.
- FG5: whole new module registered in CAD CI, affected controls and original
  two Batch B gates rerun. Local geometry proof is not structural capacity,
  full/native/Ref80/Cloud proof; automatic standards/section/load/drainage and
  incomplete support proposal remain OPEN until actually implemented.

### BB02 Product Frame Demands And Actual Extrema - 2026-11-24

Implemented the previously qualified engine as an OPTIONAL product consumer
in `services/calculators/roof_frame_analysis.py`; pinned PyNiteFEA 3.2.1 in
backend requirements. It uses actual member axes and column-head bearings,
explicit material/section/joint/restraint/load assumptions, mm->m and
MPa->kN/m2 conversion, and global-Z-up section depth. Catalog-declared
inertias are not replaced by solid-rectangle properties. Solid rectangular
area/inertias derive from actual dimensions; torsion/other catalog inputs
remain explicitly declared, not independently certified material data.
No restraints are added to stabilise a mechanism. Unsupported interior
bearings, unknown/unused cases, partial source and nonfinite/unstable
analysis reject with a source-specific error. Linear elastic demands only;
no automatic self-weight, P-Delta, buckling or connection-capacity approval.

Ownership: canonical intake/result in `drawing_set_model`; independent
saved recomputation in `drawing_sheet_scorecard`; geometry-bound protection
in `brief_materialization` and `roof_storey_surface_source`. Input/old
snapshots are not mutated. New whole test module is in the CAD CI lane;
the existing real API module includes a frame variant. Reviewer/subagent
services were not used. CAD/JSON result proof is not a new plotted force
table, CALC-TRUTH signoff or completion of the automatic design pipeline.

Acceptance contract and evidence:
- RF1: bind every member/bearing exactly once, retain source hashes and no
  input mutation. Unit source/negative tests and actual downloaded model
  recomputation verify locally; absent-input legacy behavior retained.
- RF2: actual geometry, SI conversion and section orientation. Independent
  2m analytic checks, an inclined actual axis/column-head variant, reversed
  varying loads, connected/disconnected members and a 3D torsional branch
  verify the real engine. No dummy service or mocked calculation response.
- RF3: all six force/moment equilibrium components, member axial/shear/
  bending/torsion envelopes and signed displacement. Declared actual API
  member span is 5.8m; strength moment 16.82kNm and shear 11.6kN. Its
  analytic material/load declaration is NOT a project-safe member choice.
- RF4: true extrema, not sampled bounds. Upstream sampled minimum missed
  the actual point value. NumPy polynomial interpolation/root extraction
  now queries the ENGINE field per actual physical submember, with an
  independent between-sample validity guard. Uniform/triangular analytic
  maxima pass. This is restricted to the stated linear/prismatic/linear-
  distributed-load scope; no replacement stiffness physics was written.
- RF5: real CAD ZIP readback rejects six rehashed missing/corrupt reports.
  `whole_roof_approval` and `capacity_approval` stay false; original source
  gaps remain. All existing final Batch B PASS assertions are untouched.
- RF6: whole source/Ref80/native/Cloud/automatic design closure remains
  OPEN; the following receipts prove ONLY their stated local scope.

RED receipts: `phase28i-roof-frame-adapter-red.xml` (19 missing adapter
failures), `phase28i-roof-frame-handoff-red.xml` (2 actual handoff failures),
`phase28i-roof-frame-torsion-red.xml` (missing result component),
`phase28i-roof-frame-ci-red.xml` (whole CI module absent) and
`phase28i-roof-frame-extrema-red.xml` (2 actual sampled-extrema errors),
all under scratch. First adapter run also caught a mismatch in the error
field for an unused declared case; fixed the production diagnostic, not the
test assertion. Cold inspection's first inline command had a quoting
SyntaxError and did not inspect files; its corrected execution is below.

First frozen run: 73 PASS / 2 original Batch B FAIL in 266.96s,
`scratch/phase28i-roof-frame-final.xml`. Both legacy and new frame actual
DB/API variants generated/downloaded CAD/A6/A7. Later cold reading exposed
the sampled-extrema problem; this earlier run is NOT current acceptance.
Keep its failure explanation, not a false claim that green tests proved
the envelope. Both source freezes use 1345 source/config/test files plus
installed dependency versions and HEAD; neither covers native/Cloud.

Final corrected run: **74 PASS / 2 original Batch B FAIL, 153.09s**, exit 1,
`scratch/phase28i-roof-frame-extrema.xml` and matching complete log. This
includes all 35 frame controls, existing member/storey modules and the
actual frame DB/API/A6/A7/CAD case. Legacy API was proved in the preceding
freeze, not rerun after the frame-only extrema/units correction.
Final source/dependency/HEAD freeze `phase28i-roof-frame-extrema-freeze.json`,
SHA256 `0ea539c71e43ece8850e9d3b3e65c38d567c8b5e3933ca7aff1cf7d17ce96433`,
verified before/after execution and after cold checks, then ENDED before
agent/checkpoint edits. Do not add overlapping counts as a full suite.

Fresh-process actual download readback passes:
`scratch/phase28i-roof-frame-cold-readback.log`. Corrected strength
displacement minimum/midspan both -0.088410125m; result unit metadata is
explicit. All six DXFs reopen with 0 audit errors/0 fixes. Current A6 and
A7 PDFs pass veraPDF2b; first page of each rendered/visually inspected, not
all-page/Ref80/native approval. Exact owned data audit: two earlier projects
and one corrected-run project, all associated runs/specs/floors/rooms absent.
CI selector verification **115 PASS / 22.62s**, `phase28i-roof-frame-ci.xml`,
is LOCAL selector execution, NOT hosted CI. Ruff new calculator/tests and
scoped mypy five production files pass; pip check passes. No all-repo lint
or full-regression claim. No commit/push/deploy/new native/gallery/Cloud.

Immediate remaining dependency: applicable roof design profiles and an
automatic source-bound support/member/load/section proposal, then full
drainage/assembly/readiness closure under AR1-AR7 below. The two ORIGINAL
Batch B source gates remain FAIL on four elevations and ROOF-PLAN; a demand
adapter alone must not erase those gaps or allow item 3/first deploy.

### BB02 Authorized Automatic Preliminary Roof Design - 2026-11-24

Adapter RCA before implementation (local results above supersede status): the qualified engine had
no product consumer. Existing member checks reject inclined members and
cannot represent connected frames. Add a source-bound linear-elastic
demand adapter under `calculators/roof_frame_analysis.py`, consumed by the
canonical model and independently recomputed on saved readback. Bind actual
member axes, sections, material inputs and actual column-head bearings;
derive metre coordinates without moving source geometry. Orient section
depth toward the projected global Z direction, not the engine's default
global-Y-up convention. Explicit joint/restraint/load-case assumptions are
mandatory; never add restraints to force stability. Check equilibrium and
finite results, retain signed displacements and force envelopes. Preserve
all engineering gaps: demand analysis is NOT capacity or design approval.
This adapter is a dependency of AR2/AR3, not the automatic layout/selection
pipeline itself. Candidate source/data beyond its supported contract must
fail explicitly. Existing old-run/absent-input behavior must stay unchanged.

Cold readback of the first actual adapter API ZIP exposed an upstream
extrema issue: PyNite 3.2.1 Member3D.min/max_deflection samples 100 points.
The reported strength minimum was -0.088399300559 m while actual midspan
was -0.088410125 m, outside that purported range. Do not use sampled
extrema to make a future capacity/serviceability verdict. For this adapter's
linear elastic, constant-section, linearly varying distributed-load scope,
each actual physical submember has polynomial displacement (axial degree
3, transverse degree 5). Interpolate the ENGINE displacement field in that
bounded scope, find its derivative roots with NumPy, and evaluate the
engine at all in-domain roots and submember endpoints. Independently check
the interpolant between samples; reject an unsupported/non-polynomial
field rather than return a guessed range. Keep frame analysis, not hand-
rolled stiffness physics, in the qualified engine. Add independent uniform
and triangular-load maximum-deflection REDs before the repair.

User decision: automatically design a preliminary roof using an explicit
standards basis and disclosed assumptions, rather than wait for a supplied
engineer's design. This authorizes NEW-run draft design, not fabricated
existing source, a PASS waiver, construction approval, or changes to locked
geometry/old snapshots. Close items 1-2 before first CI/deploy/item 3.

Fresh real export of the ORIGINAL declared UNIT input confirms: zero
columns; no structure_layout, structure_bearings, member_calculations or
drainage_hydraulics; two PLAN outlets only. All five failing sheets fail
only the unresolved-source criterion. Actual receipt:
`scratch/phase28i-batch-b-blocker-inventory.log`, exit 1,
CAD SHA256 `e1bd0bea365483393b48c544307b1514a5dd9dcf69940446ef87b3cd4c7decae`.
This is not evidence that an actual DB project has zero columns.
The first inspection command imported the root tests package instead of
backend tests and failed at setup; the corrected capture explicitly selects
the backend package. Neither setup failure nor partial data is a PASS.

Two independent roots must close together: the positive fixture lacks
required source, AND geometry-only solvers always emit needs-data gaps.
Supplying arbitrary test values or deleting those gaps fixes neither.
Add a deterministic design pipeline and a recomputed source-readiness
contract; retain the original raw geometry/evidence and engineering-review
disclosure. Complete preliminary input is distinct from engineer approval.

Authority research:
- [Royal Gazette structural regulation 2566](https://ratchakitcha.soc.go.th/documents/140A054N0000000000400.pdf): original 17-page regulation, not the older 2022 OCR as current authority.
- [Royal Gazette technical notice 2567](https://ratchakitcha.soc.go.th/documents/40514.pdf): 48-page technical notice found via the government DSS catalogue. Title page visually verified; text extraction is corrupted, so do NOT transcribe numeric clauses from that text. Local single reference: `scratch/roof-draft-authorities/thai-structural-notice-2567.pdf`, SHA256 `feb8c9c13b5eb4d309e7e5d3266f6255c25e2654758c33323f154617897d2207`.
- [Manufacturer Thailand structural brochure](https://www.lysaghtasean.com/th/wp-content/uploads/sites/4/2019/04/Structural-Brochure.pdf) and [Thai installation manual](https://www.lysaghtasean.com/th/wp-content/uploads/sites/4/2019/04/20160622_Specbook2016-Part5_final_P61-80.pdf): section shapes, installation context and edition-specific product data; NOT a universal capacity or availability guarantee. Do not copy an Australian capacity table into Thai product truth, select grades from an undifferentiated range, or treat graphic hatch spacing as purlin spacing.
- [Pynite FEModel3D](https://pynite.readthedocs.io/en/stable/FEModel3D.html) is a candidate existing structural-analysis engine, not yet adopted. PyPI metadata currently reports PyNiteFEA 3.2.1, Python >=3.11 and NumPy >=2.4.0. Qualify separately before changing runtime dependencies. Analysis results do not establish section/connection capacity.

Implementation and acceptance sequence (all OPEN unless independently proved):

| Task | Code ownership / dependency | Required proof before advancing |
|---|---|---|
| AR1: standards and design profile | Selected StandardProfile -> `civil.resolve_structural_profile`; new roof profile/calculator under `services/calculators/` | Pin edition, clause/page, units, applicability, source digest and explicit assumptions for loads, materials, restraint, serviceability and rainfall; visually check corrupt PDFs; do not silently change existing profiles or lower loads. Qualify a real frame solver against independent beam/truss equilibrium and deflection cases before adoption. |
| AR2: actual new-run geometry and supports | `design_runs` -> `architecture_snapshot`; existing roof coverage/storey sources, `roof_structure_model`, `roof_bearing_model` | Use actual floor regions, wall heads, columns and openings, not whole-spec boxes. Deterministic nodes/member IDs, no disconnected or unsupported members, correct support heights and load paths. If a draft support must be proposed, persist its geometry, provenance and changed reactions/quantities in the same NEW snapshot; never invent an invisible support or alter locked/old source. Missing support and unsupported topology remain explicit failures. |
| AR3: load path and candidate selection | New roof design calculator using qualified engine; existing civil functions only within their actual supported method | Derive tributary areas without holes/overlap/double counting; include covering, actual member self-weight, permanent equipment/solar and applicable gravity/wind/uplift combinations. Store source loads, reactions, deflections, forces and controlling cases. Bounded deterministic candidate search and self-weight convergence; report exhaustion/no suitable section, never default to largest and PASS. C/Z/open/cold-formed sections MUST NOT use the existing solid-rectangle check. Check applicable stability/restraints, connections and bearings with their actual source; do not treat linear elastic convergence as capacity approval. |
| AR4: actual drainage/assembly | `roof_drainage_model`, solved face/catchment geometry and catalog/profile evidence | Propose source-bound gutters, outlets, slopes/elevations, vertical discharge and real receivers; bind rainfall/runoff and compatible product ratings to every connected segment. Combined flows and overflow/fixing/roof-edge assembly checks must match actual paths; wrong diameter, wrong region, missing receiver, capacity shortfall and invalid installation remain failures. No arbitrary L/min or project-specific bypass. |
| AR5: frozen evidence and consumers | `architecture_snapshot` -> calculation truth/standards/model proofs -> shared CAD/A6/A7/A2 source adapters/readers | Recompute profile/source hashes, completeness and quantities on reload. Resolve only needs-data categories actually satisfied by applicable design evidence; preserve raw geometry records and all still-open gaps. Keep PRELIMINARY / NOT FOR CONSTRUCTION / engineer-review-required visible even when input completeness passes. CAD/JSON/numeric document displays must reference the same run/member/section/load/route IDs. Do not clear aggregate gaps merely because a sub-check passes. |
| AR6: RED-first real source regression | Original Batch B positives plus missing-source negatives, real DB/API new-run/download tests, all affected registered CI modules | Preserve original final PASS assertions; supply their positive inputs through the actual new draft pipeline with complete independently checked source. Keep the ORIGINAL zero-support/incomplete input as a negative, not relabeled safe. Assert all dimensions, inventories, forces, areas, capacities, hashes and failure paths; rejected edits/locked/old-run replay must remain unchanged. No core mocks/skips/hidden items. |
| AR7: release-1 proof then item 3 | Existing required CI/native/live pipeline and grouped Documents | Both original gates and A6 regression must pass together on current source first. Verify actual physical scale, readable labels, real native/open/download and exact-SHA Cloud/local content parity. Use compact critical failure artifacts and one final required regression closure, not repeated stable suites. First release does not close whole Goal. |

Current test/Cloud evidence above is unchanged. None of AR1-AR7 is claimed
complete from planning, source links, a physics benchmark or the user's
authorization. Business-document correctness and human CAD takeover stay
deferred; PDF/A and numeric display completeness remain in scope.

Prior AR1 isolated engine qualification, before product adoption above:
`scratch/qualify_roof_frame_engine.py` runs real PyNiteFEA 3.2.1 in the
separate `scratch/tooling/roof-draft-candidate` environment. Installed
metadata/license identifies MIT; `pip check` passes. Product requirements,
existing calculator environment, source geometry and verdict rules were
NOT changed. The first harness attempt used an incompatible extrema API
keyword and failed with TypeError; inspecting the installed signature
identified `combo_tags` for extrema, distinct from `combo_name` for point
deflection. This is harness setup, NOT a product engineering RED.

Final qualification command exits 0 with 12 analytic cases: global X/Z
horizontal beams and a 3-4-5 inclined beam, each under independent gravity,
service, strength and uplift combinations. It compares actual reactions,
zero support moments/displacement, equilibrium, shear/moment envelopes and
SIGNED local midspan deflections against separate analytical equations.
An unrestrained actual model must throw the upstream instability error;
a real 1000x load-unit mutation must fail the independent reaction oracle.
All cases repeat with identical results in the same process. Full actual
and expected numeric records, engine/dependency versions and negative
error messages are in the single generated receipt
`scratch/phase28i-roof-frame-engine-qualification.json`; log uses the same
stem. Ruff passes the harness. These are unit-style analytic benchmarks,
NOT real-project Integration/E2E tests, section design, wind-code checks,
capacity/stability/connection approval, CAD output, CI or Cloud evidence.
AR1 still needs the applicable standards/profile and production adapter;
AR2-AR7 remain OPEN. Existing 40/2 receipts remain their original scope.

### BB02 Member Calculation Source Boundary

The two original Batch B fixtures lack member and bearing data and only
provide drainage plan geometry. Geometry solvers unconditionally declare
structural/hydraulic gaps; the renderers correctly retain those warnings.
Further graphic repairs alone cannot satisfy this source contract.
`roof_structure_model` validates axes/section dimensions and
`roof_bearing_model` validates contacts, but neither calculates member
forces or deflection. The existing civil UDL beam functions are not bound
to these actual member/support inventories.

Add an optional source-bound calculation contract for the explicitly
supported horizontal simply supported solid-rectangular member under
uniform transverse load. Require both actual end supports, section,
declared service/design loads, material properties/limits and provenance.
Derive span and section properties from model geometry. Reuse the civil
beam functions; assess limits before rounding. Refuse unsupported members,
missing or stale source and fake span inputs. Expose results in the same
saved source model, without pretending this is a whole-roof, connection,
wind/uplift or buckling approval. No source gap is waived by this work.

Implemented locally in `calculators/roof_member_calculations.py`, consumed
by `drawing_set_model` and independently recomputed by the saved-model
reader in `drawing_sheet_scorecard`. Optional inputs bind every actual
member to the exact layout and bearing hashes, actual end columns, a solid
section, explicit material/load/limit values and basis references. Results
retain the unrounded acceptance comparisons. Nonhorizontal members,
non-bottom-face seats, unsupported methods, fake span overrides, missing
inventory and stale results reject. Brief/storey-surface rebuilds protect
these geometry-bound sources. No model source or old snapshot is mutated.

Genuine RED receipts before repairs: 14 calculation failures in
`scratch/phase28i-bb02-member-calc-red.xml`, two handoff failures in
`scratch/phase28i-bb02-member-handoff-red.xml`, and the bottom-face seat
negative failed with `DID NOT RAISE` before its guard (terminal evidence,
not a separate saved receipt). Five saved-report mutations update both
model/manifest hashes and still reject missing or changed calculations.

The original final run was interrupted without a terminal receipt; no
pytest process or local 55439 listener remained on resumption. Its partial
log is NOT a passing run. After restarting only the existing isolated test
database, the SAME 1343-file/dependency/HEAD freeze verified unchanged
before and after recovery: `phase28i-bb02-member-calc-final-freeze.json`.
Recovered result: **40 PASS / 2 original Batch B FAIL, 292.33s**, exit 1,
`scratch/phase28i-bb02-member-calc-recovery.xml` and matching full log.
Both real DB/API variants generate/download A6, A7 and CAD. All four PDFs
pass veraPDF 2b; two exact owned projects and their runs/specs/floors/rooms
are absent after cleanup. A6 page 1 and A7 page 1 were rendered/inspected;
this is not native AutoCAD, all-page visual, or live proof.

Actual DB column span in the analytic member variant is 5.8 m. Delivered
report gives M=16.82 vs 5.333333 kNm capacity, V=11.6 vs 13.333333 kN,
deflection=0.0442050625 vs 0.0193333333 m. Bending and deflection correctly
FAIL; shear PASS. These declared analytic material/loads are NOT a real
project member selection, engineering approval or a safe section. Reports
currently live in DrawingSetModel JSON, not a plotted calculation table,
CALC-TRUTH signoff or the live UI. `whole_roof_approval` remains false and
all source gaps remain. The two original Batch B assertions still fail on
four elevations and ROOF-PLAN; do not weaken or delete them.

After that freeze ended, CI inventory RED exposed two missing whole source
modules, then the existing inventory check exposed hatch-visibility and
parking controls missing from the CAD lane. Register all four whole
modules, retaining the existing real API module. Receipt:
`scratch/phase28i-bb02-member-ci-red.xml` (two genuine failures), followed
by `phase28i-bb02-member-ci.xml` **114 PASS / 25.33s**, and actual selected
modules `phase28i-bb02-member-ci-selected.xml` **50 PASS / 17.11s**.
These counts overlap; neither is a hosted CI execution or full regression.
Only test import formatting and CI selection changed after the frozen
40/2 run; production source did not change. Scoped mypy passes five files;
Ruff passes the new calculator and its unit module. The broader seven-file
Ruff invocation also finds existing/shared style and import diagnostics,
so there is NO all-lint-green claim. No first CI/deploy or item 3.

### BB02 Roof Plan Material Occlusion

The declared five-part model is correct, but both
`_draw_solved_roof_plane` and `RoofPlanGenerator._draw_frozen_roof_sheet`
hatch every complete face. Where an upper face overlaps a lower face,
both material patterns remain visible. Compute plan visibility from the
actual affine face elevations, not input order, bounding rectangles or
floor labels. Clip only material notation to visible polygon regions,
preserving holes and disconnected pieces. Model boundaries, area takeoff,
dimensions and source hashes stay unchanged. Keep the source contours as
coordination references; full hidden-edge and elevation coordination is a
separate remaining part of item 2, not proved by clipped hatch alone.

RED: three unit cases before implementation,
`scratch/phase28i-bb02-occlusion-red.xml`; independent replay of the previous
actual downloaded CAD found 29625 mm of lower material strokes behind the
upper roof. New source-depth partitioning uses planar height differences
and Shapely splitting/intersection; it preserves holes and disconnected
visible patches and refuses coplanar overlapping owners. Both CAD and A7
use those regions solely for pattern clipping, retaining the original
pattern anchor, complete boundary, model area and source hashes.

Local result: 5 PASS / 2 original Batch B FAIL in 270.13s,
`scratch/phase28i-bb02-material-occlusion.xml`. Both actual DB/API/CAD/A6/A7
cases PASS. Independent CAD readback finds no lower hatch stroke longer
than 0.001 mm inside the upper cover in the declared five-part case.
All five plotted PDF source areas and the section strokes still match.
Both new A6/A7 PDFs pass veraPDF 2b. Ruff and scoped mypy pass.
The two original assertions and their source-gap failures are unchanged.

The optional PDF adapter additionally refuses missing or duplicate roof
owners before the visibility map can collapse them. That intake guard
was added during the local run; no frozen-source/exact-SHA/live claim is
made for this result. Next acceptance must include the final frozen source.
Full hidden contour rendering, elevations, default Brief conversion and
actual structural/drainage/junction input closure remain OPEN. No first
CI/deploy or item 3.

### BB02 Declared Storey Roof Surfaces

`freeze_roof_storey_coverage` freezes exact storey coverage but leaves the
old envelope roof as the only projected surface. Use the canonical gross
floor regions and explicit per-level roof declarations to solve each
actual exposed region in a new run. Verify the parcel, source datums,
disconnected lower parts, vertical ordering and deterministic source
replay. Do not overwrite editable roofs, change old snapshots, infer
supports/flashing, or turn the old coverage polygons into a guessed slab.
Roof plan, sections, elevations and quantity consumers must use the same
frozen parts; dimensions and notes must stay readable at actual scale.

The real DB/API test first failed with
`RUN_KEPT_SINGLE_ENVELOPE_INSTEAD_OF_DECLARED_SURFACES` (11.01s).
New optional spec declaration `roof.storey_surfaces` provides each floor's
family, pitch, direction, overhang and eave. New-run snapshots derive
deterministic surface IDs and ordered vertices from the exact floor
profiles; the editable parent stays unchanged. The reader reconstructs
the entire inventory and the architecture calculation exposes the same
area/source basis. No automatic default roof conversion or structural
and drainage approval. Small disconnected lower portions are preserved
source regions, not newly invented rooms.

Source validation and warning controls: 18 focused PASS. Negatives cover
missing/duplicate levels, protected or geometry-bound parent, parcel
overflow, mismatched upper-wall datum, vertical clash, changed hash,
surface area/vertex/floor and removed surface. A genuine CAD generation
failure exposed 5 roofs' notes retaining a provisional preview scale.
The final-font rails now refit before fitting the receiving sheet. The
multi-level coordination contract explicitly declares A0 / 1:100; the
independent reader validates that scope, scale and physical plot binding.
Only these multi-plane coordination sheets change, not one-roof defaults.
The optional A7 plot remains independently scaled and its plotted areas
and text collisions are tested, not inferred from its title.

Infrastructure: one local API attempt ended on connection refusal because
the isolated PostgreSQL process was stopped. The existing isolated data
directory was recovered and the real API was retried; do not count that
connection error as a product RED. A later unit/original-Batch run omitted
the explicit test URL and likewise returned 15 PASS / 2 setup ERROR.
Those are not full Batch B results.

Actual multi-storey API and frozen CAD/A6/A7 now pass the declared-input
case. The upper plan area including 500 mm eave is 62.438 m2; lower
parts are 2.910625, 2.98125, 12.074375 and 0.925 m2 (18.89125 m2 total).
All five source areas survive plotted PDF readback, using closed-chain
or native rectangle operators and excluding title-block geometry. The
area comparison accounts for PDF coordinate precision (1e-5 relative);
it is not permission to change engineering source values.
CAD coordination sheets are A0 / 1:100. Standalone A7 is A3 / 1:100;
standalone A6 cuts are 1:100 and 1:150, each independently measured from
its delivered strokes. Both PDFs pass veraPDF 2b. No overlapping text
spans or off-page spans in this A7 sample.

This remains optional declared `roof.storey_surfaces` intake, not default
Brief conversion or support/connection approval. Multi-level hidden-line
presentation, authored bearing/drainage data and full positive Batch B
source closure remain open. See
`scratch/phase28i-bb02-storey-release-temp/test_declared_storey_roofs_rep0/storey-roof-readback.json`.

Final combined result: 17 PASS / 2 original Batch B FAIL in 262.71s,
`scratch/phase28i-bb02-storey-release.xml`. Both real local API cases
(declared multi-level and legacy A6/A7/drainage control) PASS. The 1340
source/dependency inputs are unchanged. Ruff passes and scoped mypy
reports no issues in 8 production files. Both original Batch B failures
still report the four elevations and roof plan below the local contract;
no original assertion was removed or relaxed. Item 2 is not closed.
No CI/deployment, native multi-level acceptance or item 3.

### BB02 Declared Split Catchments

`roof_drainage_model.validate_roof_drainage_layout` supports one path per
face in layout version 1. `validate_roof_drainage_hydraulics` charges the
entire projected face area to that one outlet, so it cannot represent a
declared split on an irregular face. Keep version 1 and the existing
archived bytes. Add version 2 with explicit plan polygons and paths;
require one partition per actual face, no extra area, missing area or
overlaps, and paths contained in their assigned polygon. Bind the
calculation to the validated polygons and existing layout hash. Prove the
area/flow inventory in real stored CAD/A7 with A6 regression. Do not infer
catchments, select ratings or clear engineering gaps.

Local RED: 8 actual source-consumer failures before product changes,
`scratch/phase28i-bb02-split-red.xml`. Version 2 now checks the ordered
simple rings, unique area ownership, complete face coverage and routing
within the assigned ring. Version 1 retains the whole-face calculation.
The independent shared-run case detects 26.4 L/min against an explicitly
declared 24 L/min test rating; neither is a project approval.

The first real API run created readable files but the old PDF test
enumerator missed an explicitly closed concave ring. It now compares
every measured side to the model polygon, including re-entrant edges,
instead of relying on the PDF close-path flag. Actual DB, frozen run,
CAD and PDF readback on the 33 m2 test gable: 4.125 and 12.375 m2 per
side produce 3.3 and 9.9 L/min respectively; all four paths, gutters and
outlets verified. A6 and A7 are physically 1:75. A7 uses two pages for
the plot and continuation notes. The four rating rows are at least
2.5 paper mm, not overlapping; downloaded A6/A7 both pass veraPDF 2b.
The test provides synthetic declarations in an owned database record;
no new user authoring UI and no engineering sign-off are claimed.

Final same-state run: 53 PASS / 2 original Batch B FAIL in 284.46s,
`scratch/phase28i-bb02-split-current.xml`; 1338 source/dependency inputs
unchanged, Ruff and scoped mypy pass. Both owned real API cases pass.
See `scratch/phase28i-bb02-split-current-temp/test_declared_irregular_roof_o0/`
for the readback receipt, A6/A7 and CAD ZIP. The four elevations and roof
plan remain below the existing local Phase 28 source contract. No hosted
run, deploy, or item 3.

Remaining multi-level geometry diagnostic on the separate existing
house: the upper source zone is 42.23125 m2 and the four exposed lower
regions sum to 18.89125 m2. The computed 0.50 m upper eave candidate is
62.438 m2 and inside this parcel, but overlaps 8.01625 m2 of the lower
regions in plan. That is not a solved vertical junction or lower roof.
Do not erase the lower areas or the missing support and discharge notes.

### BB02 Declared Gable With a Recess

The new projection can retain concave source faces, but the editable
roof intake still restricts gable footprints to four rectangular corners.
Use an explicitly declared outline with two continuous gable planes at
the declared pitch. Clip both planes to the actual ordered plan. Derive
ridge segments only where both faces have the same shared boundary;
never bridge an open recess. Verify the exact plan area, rise, two
slopes, shared-edge inventory, repeatability and actual A6/A7/CAD.
This proposal does not decide the lower roof's eave or design an
independent cross-gable intersection, structural supports, or drainage.

Real DB RED: rectangle-only rejection before implementation,
`scratch/phase28i-bb02-gable-red.xml` (1 FAIL). The editable intake and
frozen-model reader now use the declared polygon solver only when the
outline is explicitly supplied. The legacy rectangle solver is unchanged.
The opposite-slope test also rejects marking a one-sided high edge as a
ridge. Declared trim uses each oriented exterior edge, not a global center.

Local DB/API and saved-file proof: 15 PASS / 2 original Batch B FAIL,
`scratch/phase28i-bb02-gable-current.xml` (1338 frozen inputs unchanged).
The eight-corner test outline yields 33.000 m2 and a 3000 mm ridge segment
without bridging the recess. A6 and A7 plot at 1:75; the measured A7 ridge
is 2999.999 mm at that scale. Both PDFs passed veraPDF PDF/A-2b. This covers
the two planes of one declared gable, not automatic roof coverage at two
levels, compound gable/hip, or engineering support/drainage. The four
elevations and roof-plan source gaps still block both original Batch B
tests. No first CI/deploy or item 3.

### BB02 Irregular Roof Projection

Both the CAD/A6 roof section emitter and its truth gate span the minimum
and maximum boundary intersections per face. This is only valid for a
one-interval cut. A U-shaped planar face produces two intervals, and the
old output silently bridges the courtyard. The elevation renderer and
reader also use a convex hull even when the plan boundary is concave.

Before feeding storey roof faces into the generators, add closed-source
tests for forward/reverse finite cuts and a notched silhouette. Preserve
all actual spans, reject source-correct-looking bridge edits on readback
and retain the existing convex profile geometry. This validates projection,
not the design of a new roof surface or an assembly approval.

Three projection RED in 4.19s (two finite cuts plus an orthographic
recess) and one real editable DB intake RED in 6.89s (rectangle-only
rejection). No code made the legacy incomplete Batch B source appear
resolved. Declared mono-pitch outlines now use their actual ordered
polygon, not a bounding rectangle, and the editable spec persists
the actual boundary. Same-spec repeat returns the same solved hash.
A rehashed wrong face still fails source recomputation.

The CAD/A6 section clips to exact face spans; the source reader
enumerates boundary partitions and tests interval occupancy separately.
The concave elevation uses a union of projected face polygons instead
of the old convex hull; the convex legacy projection remains intact.
Visual readback exposed two additional defects in the declared case:
A7's depth dimension assumed fixed corner indices, and the roof fall
arrow averaged vertices into the recess. The regenerated PDF and CAD
use the actual extents and keep the slope strokes on the roof.

Final frozen run: 14 PASS / 2 original Batch B FAIL in 148.38s,
`scratch/phase28i-bb02-irregular-current.xml`, 1338 unchanged inputs.
Real DB/API downloads confirm the eight-corner test roof, 33.000 m2
plan area, A7 at 1:75 and both A6 sections at 1:75 matching the CAD.
The A7 depth stroke is vertical outside the cover and the numbers
and slope marks were read from actual output. A6/A7 veraPDF 2b,
Ruff and mypy pass. No new native or Cloud claim.

Explicit irregular mono-pitch input is not a substitute for the
original brief's gable: compound gable/hip and multi-storey junction
geometry plus actual support/drainage remain open under item 2.

### BB02 A-301 Final Dimension Ink

In the native A-301 PDF, the 6.80 m and 15.50 m text bounds intersect
dimension strokes. The saved DXF independently reproduces this:
the two main lines penetrate the respective text bounds by 2250 and
2625 model mm. The existing contributor-level test only measures small
labels before final scaling or WCS/viewport rotation.

`_add_measurement_annotation` anchors a small label 130 mm from the
line. `_normalize_text_for_scale` then grows that label to 375 mm at
1:150 without relocating it. The copied TEXT's reading angle is
preserved independently of the model's rotation. Fit the numeric label
from final font bounds and actual measured line direction, outside the
roof and its dimension strokes, in the same final-scale loop. Preserve
all measured endpoints, ticks, the original value and the physical scale.

Five real RED at bearings 0/33/90/180/270 degrees before the fix,
`scratch/phase28i-bb02-final-dim-red.xml`. The new final-scale fit
selects the exterior normal and uses the final text envelope and the
unchanged measurement and tick strokes. It does not change legacy
unbound roof labels, roof geometry, window data or source quantities.

Final scoped run: 12 PASS / 2 original Batch B FAIL in 140.67s,
`scratch/phase28i-bb02-final-dim-current.xml`, 1338 unchanged inputs.
The real API ZIP preserved 6.80 m and 15.50 m at actual 1:150 with
final DXF ink clearance 1.85 paper mm on both labels. Real A6/A7
matching CAD proof still passes, both PDFs pass veraPDF 2b.

Fresh exact downloaded ZIP: AutoCAD A-ARCH opened, saved, reopened,
and AUDIT found/fixed 0 errors. Published nine actual sheets. A-301
on page 5: measured dimension strokes are true 1:150, no strokes
cross either numerical bounding box, and physical print clearance
is 1.89 mm for both. Only local product evidence:
`scratch/acceptance-runs/phase28i-a301-dimension-ink-20261124/native-dimension-readback.json`.
Ruff and mypy pass. CI includes the same contributor and API lanes;
not sent to hosted Actions. Actual per-storey pitched roof surfaces,
assembly, drainage and wall/slab junction source gaps remain; no
release, Ref80 claim, or item 3.

### BB02 Storey Roof Coverage Basis

The draft rectangle has no evidence of which area belongs to each
storey. Use the same room, wall-strip and landing geometry as the frozen
floor profiles, before applying the stair slab cut. Traverse storeys
from highest to lowest; a lower footprint contributes only its area
outside the union of higher storey footprints. Keep all disjoint rings
and intentional holes; do not replace a zone with its bounding box.

Acceptance: frozen geometry and saved A-301/ROOF-PLAN must preserve
each floor identity, region and ring at source coordinates and expose
the limits separately from the legacy preliminary roof envelope.
Verify overlap/union against source solids and preserve the old case
without a derived basis. No pitch, overhang, bearing or hydraulic
conclusions follow from the plan-area partition.

The A-301 checkpoint passed in the real API with 23 scoped PASS / 2 original
Batch B FAIL (146.57s, 1338 unchanged inputs). Upper footprint 42.23125 m2
plus remaining lower 18.89125 m2 in four disjoint areas; exact WCS five
rings, verified rotation, A-301 1:150 unchanged, A6 equals CAD at 1:75.
The compatibility run initially found the coverage note was mandatory on
old data and the test compared rotated CAD with local XY. Both repaired.
The archive's generic plot preview substitutes rectangles for missing
Arial Unicode; it is not native AutoCAD text evidence.

RCA for paired coverage PDF: `RoofPlanGenerator.generate` still consumes
only the legacy roof-plane drawing, even when the immutable composition
includes a storey coverage basis. Produce a source-bound A7 sheet with a
physical scale using the same regions as CAD, without labeling the
envelope or the new rings as complete roof construction.

Paired A7 proof: real API RED in 16.91s with absent coverage metadata.
The first implemented run showed the test was reading the drainage scale
from every PDF page. The reader now verifies that scale on the actual
drainage plot page; the new coverage page is independently measured.
Final frozen run: 12 PASS / 2 original Batch B FAIL in 141.43s,
1338 inputs unchanged, `scratch/phase28i-bb02-a7-coverage-current.xml`.
A7 retains its 1:100 drainage plan and adds a 1:75 coverage page. The
reader checks all 89 polygon segments, physical 5 m scale bar and text
bounds from actual PDF bytes, and the matching five CAD rings in WCS.
A6 still matches CAD at 1:75; A6 and A7 both pass veraPDF 2b. The A7
coverage page was viewed. Mypy and Ruff pass.

Native diagnostic on earlier API download with identical coverage
feature: A-ARCH clean open/save/reopen (0 errors/fixes), published all
nine architecture layouts. The A-301 legend renders as actual readable
text; the generic reader's missing-font rectangles are not native.
However, actual Native A-301 PDF has dimension strokes crossing 6.80 m
and 15.50 m labels. Horizontal ink crosses y=145.36 pt, and vertical
ink x=313.10 and 319.13 pt inside text bounds on page 5.
`scratch/acceptance-runs/phase28i-a301-storey-coverage-20261124/`.
Next RCA: `_add_measurement_annotation` sets the lane before discipline
scale normalization. Audit that lane after font resizing and view
rotation; retain actual measure endpoints and physical scale.
No upgrade to pitched/storey roof surfaces, native quality PASS,
engineering closure, deployment or item 3.

### BB02 Source-Owned Roof Eave

Real Brief capture: upper FFL is 3.000 m and all 20 upper wall sources
end at +5.800 m. The one draft roof has null floor ownership and eave
+6.000 m. `_materialize_brief_geometry` already knows the selected floors
and runs after walls are flushed. `_ensure_roof_plane` ignores that
geometry and multiplies the count by the nominal storey height.

Use the highest participating floor and uniform, same-spec exterior wall
tops for the preliminary roof datum. Record the floor and wall references;
never equate the datum with structural contact or load capacity. If there
is missing/mixed wall source or more than one top elevation, keep a
warning rather than selecting an arbitrary wall. Preserve declared and
protected roof data. Do not silently change footprint coverage; the
separate whole-spec envelope gap stays open. Prove persisted/rerun/export
parity through a real Brief, frozen run, CAD and A6/A7 downloads.

The real API baseline failed in 8.32s: null owner and +6.000 m, versus
persisted upper floor ID and independently measured +5.800 m.
`_read_roof_eave_wall_source` now uses editable exterior source walls of
the selected floor and current spec. Actual readback has ten source IDs,
FFL 3.000 m, wall height 2.800 m and eave 5.800 m. A changed real wall in
the owned draft test makes the basis ambiguous, emits the warning and
clears the derived owner; restoring its height reproduce the solved
source. Existing geometry-bound drainage is not recomputed or silently
transferred to a different spec. The old archived snapshot is untouched.

Final frozen run: 12 PASS / 2 original Batch B FAIL in 149.15s,
`scratch/phase28i-bb02-eave-current.xml`; 1337 inputs unchanged. Real
A6/A7/CAD downloads verified, with A6 two A3 section pages at 1:75,
two FFLs and 12 matching structural outlines per cut. A7 actual plan at
1:100, paired CAD, 2 outlets and 2 flow paths. Both PDFs pass veraPDF 2b;
no overlapping PDF text spans above 0.5 square points in this sample,
and the A6 plots were opened visually. Ruff and mypy pass.

Remaining: the actual footprint is still a preliminary whole-spec
105.4 m2 plan, not the roof-zone coverage model the report requests.
No structural bearing claim: parts of the roof profile still sit above
visible wall heads at the cut. Resolve per-floor/zone coverage and the
actual roof assembly, drainage and slab-junction sources. Both original
Batch B tests remain unchanged and RED; no CI, deploy or item 3.

### BB02 Frozen Roof Gap Readback

A fresh replay of the two original Batch B fixtures isolates the same
single failed criterion on ELEV-S/N/W/E and ROOF-PLAN:
`no_unresolved_source_markers`. Slab, openings, roof edge ink and
drainage PLAN criteria pass in this deliberately incomplete unit design.
The actual local API ZIP also prints `ELEVATION_STOREY_GAP` on S/W/E.
Its Dining Room wall 3be78a1d intersects the net upper slab on its whole
axis but only 77.8% of its strip. A single height or centreline test
cannot safely substitute for source coordination.

RCA: `drawing_sheet_scorecard._score_sheet` only treats the DXF markers
as evidence for this criterion. `_read_roof_edge_source` already checks
the frozen model hash but its callers do not reconcile these warning IDs
against that model. Deleting or substituting ink must not make a sheet
appear resolved. Restore the source-to-DXF check without weakening the
existing gates, modifying prior models, or synthesizing missing inputs.

Final evidence: six real RED in 14.72s on deleted, hidden, wrong-hash
and replacement-text warnings. The original reader still failed these
samples for other warnings but missed the specific corruption. All six
now identify exact sheet, roof identity and gap code in a saved DXF.
`phase28i-bb02-roof-gap-current.xml`: 97 PASS (includes CAD/A6 paired
readback), 2 original Batch B FAIL in 74.51s; 1337 inputs unchanged.
Ruff and mypy pass. Archived real API CAD recomputes its original scorecard
without change; no change to model geometry, plot, release or Cloud.

Next actual generator dependency: the Obsidian report's A-301/A-401/A-501
items require storey-specific roof coverage. `brief_materialization.
_ensure_roof_plane` still calls `_project_wall_extent` across the entire
spec in its implicit-footprint path and derives eave Z by storey count.
It emits `ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT` and a single
rectangular solution. Prove source-specific roof zone ownership and
elevation/section/plan parity before replacing the fallback; do not
silently narrow roof polygons, move walls, lower eaves or imply support
approval. Wall/slab partial-width contact remains a separate source issue.
Context: `ctx_c5a1b6affb_0003`, `ctx_333c79b6fc_0156`;
canonical CodeGraph `propose_wall_datum` and the on-disk Obsidian report.

### BB02 Declared Roof Bearing Geometry

`drawing_set_model._validate_site_roof_and_footings` validates the roof
member axes and column envelopes independently. Neither its source map
nor `drawing_sheet_scorecard._read_roof_edge_source` binds a declared
bearing to a member station and a frozen column head. A valid model hash
alone cannot establish that geometric relation.

Acceptance: reject a foreign member/layout, missing column, invalid
station, point outside the column, or inconsistent head level at both
input and saved-package readback. Retain member, column, exact contact
coordinates and evidence references on allowed declarations. Missing
declarations remain unknown. This does not certify connection solids,
loads, capacity, or the real project bearings missing from Batch B.

RC evidence: the final test-only baseline was 9 genuine RED in 6.70s
(`scratch/phase28i-bb02-bearing-red.xml`). An earlier positive-control
run stopped at pre-existing footing/column issues in the archived fixture;
the final baseline compares against those unchanged findings instead.
Both the handoff and the saved-model consumer now call
`roof_bearing_model.validate_roof_bearings`. The source map records the
owning layout, both IDs, and contact XYZ in mm. No bearing marks are drawn
and none of the existing roof gaps are cleared.

- Same-state local verification: 91 PASS / 2 original Batch B FAIL,
  70.06s; `scratch/phase28i-bb02-bearing-current.xml`.
  1337 execution inputs verified unchanged; Ruff and mypy pass.
  Includes finite CAD/A6 readback and all nine new cases.
- Remaining closure: obtain actual member/support assembly and drainage
  design values from the project source; reconcile fascia/fixings and
  soffit source; resolve genuine partial-contact wall/slab level conflicts
  in authorized source geometry, not in plot output. Both original
  quality gates must pass with A6 on the same inputs before first CI/deploy.
  No claim of new live Cloud, Ref80, structural capacity, or item-3 work.

Context receipts: `ctx_c37ffc2a66_0001`, `ctx_4ca01db055_0000`;
canonical CodeGraph query `validate_roof_structure_layout`, checked
against the current DrawingSetModel and sheet-reader sources.

### BB02 Roof Conveyance Rating Evidence

RCA: `validate_roof_drainage_hydraulics` compares declared outlet ratings
with runoff but silently never checks a supplied gutter or shared discharge
chain. Independent 1:1 outlet checks can look sufficient while a common run
cannot convey their combined design flow. Accept optional declared ratings
for the complete gutter inventory and an outlet-to-run-to-receiver graph.
Use unthrottled design flow for each upstream contributor; never truncate
flow to an undersized outlet rating. Reject cycles, unknown/repeated
identity, unreachable segments and missing outlet inputs. Preserve
capability/engineering gaps: supplied ratings and reference strings do not
alone prove installed slopes, actual downstream catchments or sign-off.

- Real RED: 7 failures before the validator, `scratch/phase28i-bb02-conveyance-red.xml`.
- Final frozen run: 10 PASS / 2 original Batch B FAIL in 49.02s
  (`scratch/phase28i-bb02-conveyance-current.xml`), 1336 input files
  unchanged. Eight new source/output checks pass and the paired A6 and
  legacy outlet-only readbacks remain green. Ruff and mypy pass.
- Saved CAD/A7 show test-supplied common-run design flow 79.79625 L/min
  against 50 L/min rated capacity, explicitly SHORTFALL even though
  the downstream graph exists. A7 actual 1:50, one A3 page (spare plot
  space used without changing the scale); opened rendered output and
  veraPDF PDF/A-2b pass. Artifacts in
  `scratch/phase28i-bb02-conveyance-temp/hydraulic-drawing-pair0/`.
- OPEN: independent real project support/drainage evidence and actual
  positive-contact wall gaps. No closure of item 2, no item 3 or deploy.

### Batch B: Physical Storey Junction

The fresh A6/CAD replay confirms the wall-datum proposal deliberately kept
partially covered wall strips at 2800 mm. Example: wall 3be78a1d has 77.8%
net slab coverage (not an export-rounding error). Do not extend a whole wall
across an uncovered span or change an existing snapshot.

Separate failure in the facade diagnostic: `elevation_storey_projection`
uses the slab's one-dimensional elevation interval to infer an actual
junction. A net slab can project behind aligned walls without intersecting
their shared contact strip. Verify the shared strip against the actual plan
region; preserve genuine level mismatches, including partial contact. Never
turn a visual overlap or the absence of a contact into verified bearing.

Fixed the shared CAD/A2 source projection and the independent CAD truth
reader; neither changes a wall, slab, or historical snapshot. The new
disjoint case was RED while the partial and actual contact controls passed.
Final frozen verification: 15 PASS / 2 original Batch B FAIL in 38.12s
(`scratch/phase28i-batchb-junction-current.xml`), 1336 inputs unchanged;
Ruff and mypy pass. This same run proves the A6 declared demo and the two
real snapshot replays still pass. It is not a new A6 hosted test.

Remain on prerequisites 1-2. Actual positive-contact height mismatches
must either be repaired within authorized source geometry or kept as gaps.
Full roof engineering proof still needs actual support/member assembly and
full roof drainage inputs. No new CI, deployment, or wider item-3 audit.

### BB02 A6 Canonical Section PDF

RCA before changes: the production export service builds
`GeneratorInput.dxf_composition` and `geometry_data` from the same snapshot.
A6 ignores the composition. Its legacy cut routine filters along a primary
axis, extends slabs to at least 20 m, and joins roof vertices projected onto
X. None of those operations is a finite section. Draw A6 from the canonical
section vectors (the same contributor as editable CAD), not a second
geometric interpretation. Fit readable type and reserve a measured plot
area at the stated physical scale. Verify finite roof, wall/slab and member
ink using the delivered CAD and opened PDF aligned at the actual cut ground.
Keep geometry-only legacy inputs separately labelled and retain gaps.

Actual one-floor replay isolated the remaining red to the off-cut footing.
The old view picked the first tied centre-distance candidate; canonical
member ordering chose the other side. Both used source lower-left X/Y as
centre and reused width for every section direction. The plan and independent
structural reader define the source box as X/Y through X+width/Y+length.
For explicit boxes, order candidates by true distance to the finite cut,
then stable source position and ID. Draw the exact cut interval when cut,
otherwise draw and label a definite source projection, with no source rewrite.

Release-1 checkpoint: source-corner tests were genuinely RED twice with
600 mm error and different footing IDs on reversed archive input. After
fixing the shared projection, the focused run was 12 PASS / 2 original
Batch B FAIL (`scratch/phase28i-two-release-cut-current.xml`); both archived
inputs were replayed against fresh CAD from their unchanged snapshots.
The real local Brief/DB/Generate/Download integration was PASS
(121.34s, 1336 frozen inputs unchanged): on the same run, A6 2 actual
A3 pages at 1:75, 2 FFL lines and 12 structural outlines per cut, roof
segments respectively 2 and 1, paired CAD source-truth PASS.
`scratch/phase28i-release1-a6-api-temp/test_real_explicit_roof_input_0/`
contains the real downloads and SHA receipt. A6 veraPDF PDF/A-2b PASS.
Documents shows A6 in CAD Set and groups the cards; optional A6 has a
single-export action and does not block the unchanged Generate all batch.
DocumentsPage 59 PASS and TypeScript, Ruff, mypy pass.

Release-1 remains blocked on prerequisite work, not on deploying a build:
the two original positive Batch B gates are still RED. The fresh local
download independently exposes roof support/structure, drainage sizing,
fascia/fixings and soffit gaps; three facades in that case also report
`STOREY_JUNCTION_UNRESOLVED:L1-L2` (source includes 2800/2850 mm lower
walls, slab soffit 2850 mm). Do not turn an unrelated CAD truth PASS into
a complete quality PASS, or use a rendering-only extension to hide it.
No push/deploy, Cloud parity claim, or bathroom edits in this checkpoint.

### BB02 Member Section And Elevation Projection

RCA before changes: `draw_section_views` intersects frozen architectural
roof faces, but ignores declared member axes. `draw_elevation_views` and
`ElevationGenerator._draw_facade` likewise project roof cover only.
`ElevationGenerator._roof_models` also drops frozen roof coordination
gaps instead of carrying them to the printed A2. Context: local index
`ctx_ab196f13e1_0001`, `ctx_12ac4fc9c9_0000` and the Report roof issue.

Use the exact saved roof axes: clip coincident members to the finite cut,
and mark a transverse axis crossing at the intersected XYZ without implying
a cut solid. Do not draw disjoint axes on sections. On elevations, use
separate labelled dashed reference ink in A-401 and A2; do not alter the
facade contour or claim visibility through the roof. Preserve warning codes.
Check actual artifacts and plot scale, not counts or JSON alone.

- RED: 2 target failures, no member ink in either CAD projection,
  `scratch/phase28i-bb02-member-views-red.log`.
- Final focused run: 4 PASS in 27.72s, 1335 frozen inputs unchanged,
  `scratch/phase28i-bb02-member-views-current.xml`; Ruff and mypy pass.
  This includes the existing no-member A2/CAD pairing. The new paired
  verifier registers to the PDF's wall geometry and rejects a displaced
  member vector even when length, dash and label remain unchanged.
- Actual saved pair:
  `scratch/phase28i-bb02-member-views-temp/member-projections0/`.
  A-401 viewport at 1:150; A-501/A-502/A-503 at 1:75. The test independently
  measures the clipped XYZ axis, its transverse point and the disjoint cut
  with no member ink. A2 reads back all four previews and carried roof
  warnings; west plot visually opened. Actual A2 veraPDF PDF/A-2b PASS.
- OPEN: A6 PDF still uses an independent legacy roof edge approximation
  (`SectionGenerator._draw_section_cut`); no A6 parity from this evidence.
  Complete structural sections, bearing evidence, real project inputs and
  Batch B still open; no full, native, Cloud/live or deploy result.

### BB02 Roof Member Source

RCA before renderer changes: `solve_rectangular_roof` returns architectural
surfaces and explicitly no member design. Exports retain roof properties,
but `_validate_site_roof_and_footings`, `_build_source_map` and the solved
roof view have no structural member geometry contract. The observed fascia
and wall-top alignment is not evidence of bearing. Context receipts:
`ctx_85d7800845_0146` (Batch B source inventory) and
`ctx_2997292120_0026` (report roof/section RCA).

Add optional straight-member axes supplied explicitly in mm: exact roof
geometry and owner, nondegenerate XY/XYZ, supplied section dimensions,
material and evidence reference. Reject unknown/repeated IDs, foreign roofs,
axes outside the roof footprint or above the surface, and malformed sources.
Persist exact source-map paths and compare editable printed-plan axis
coordinates and tags against the frozen model. Member geometry is not proof
of connections, bearing, material capacity or structural approval. Still
require those inputs for engineering closure and preserve the gap markers.

Implemented the optional `properties.structure_layout` source and editable
monochrome dashed axes in ROOF-PLAN and A-301. The drawing-set reader matches
member IDs, exact plan endpoints, section dimensions, viewport inclusion and
source paths; the source map links back to the supplied XYZ/section/evidence.
Checking an axis against the frozen roof faces does not check the solid
section, wall/support connection, bearing or structural sizing.

- Before production edits: seven genuine REDs (missing ink, invalid declared
  source silently ignored), `scratch/phase28i-bb02-member-red.log`.
- Final: 16 scoped PASS in 25.37s,
  `scratch/phase28i-bb02-member-current.xml`; actual saved ZIP
  `scratch/phase28i-bb02-member-temp/member-package0/roof-member.zip`.
  Actual A-301 viewport 1:50. Rewritten/moved, removed, hidden and cropped
  axis controls fail readback as expected. Ruff/mypy pass; 1335 inputs
  verified unchanged during the run.
- OPEN: real project member/support evidence, section/elevation member
  projection and PDF parity, original Batch B quality gates. No new native,
  full regression, deployment or Cloud result. Keep all structure warnings.

### BB02 Hydraulic Drawing Readback

Context receipt: `ctx_d23ed9bb81_0000` (this RCA),
`ctx_4ca01db055_0000` (`.planning/STATE.md`), and active 28I plan.
RCA before renderer edits: `_draw_solved_roof_plane` and
`RoofPlanGenerator._draw_frozen_roof_sheet` print plan geometry and diameters
but do not print the checked design flow and supplied ratings. The CAD
note rail fits only the original mandatory notes. The saved-file scorecard
checks the drainage paths but cannot detect a missing or altered rating row.
Print one shared, measured note block from the bound source, verify actual
text independently in both outputs, and retain both engineer-input gaps.

Second fault isolated by saved-ink readback: legacy `_draw_auxiliary_views`
used the pre-annotation roof bounds; the new text read back from modelspace
but projected outside ROOF-PLAN. Fit the hydraulic note rail using shared
final text extents before recording the viewport or placing following views.
A-301 uses that rail in its own viewport. A7 puts the capacity report and
its warnings in a measured second column; overflow remains explicit.

- Three original REDs (no printed rows) in
  `scratch/phase28i-bb02-hydraulic-drawing-red.log`; subsequent genuine
  viewport clipping was caught before the viewport repair.
- Affected roof tests: 37 passed in 28.55s. After a variable naming/type
  cleanup, all eight saved-output controls passed again in 13.50s. They
  independently read published numbers and projected area, compare the
  paper scale to the title block, measure CAD text and bounds in both DXFs,
  and reject replaced, removed, hidden, clipped or undersized CAD notes.
  No test relaxation. Ruff and mypy pass. The 1334-file input freeze verified.
- Actual fixture output:
  `scratch/phase28i-bb02-hydraulic-drawing-temp/hydraulic-drawing-pair0/`.
  A-301 and ROOF-PLAN at 1:50, 3 mm hydraulic notes. A7 single A3 page
  at 1:50; Poppler visual review complete and veraPDF PDF/A-2b PASS.
  The fixture's supplied ratings are illustrative, not design approval.
- Still OPEN: real project ratings/rainfall, roof structure, the two Batch B
  whole-quality gates, Ref80, native and exact-SHA CI/Cloud/live. Neither
  hydraulic nor roof structural warnings were removed. No deploy.

### BB02 Hydraulic Source Binding

RCA before production edits: `roof_drainage_model.validate_roof_drainage_layout`
proves eave, flow path and outlet plan geometry only; a drawn diameter does not
prove capacity. `geometry_loader._parse_roof_planes` and the DB adapter retain
plan layout but do not interpret hydraulic inputs. `drawing_set_model` validates
the plan but does not reject stale hydraulic evidence.

Check a supplied design rainfall and runoff coefficient against projected
frozen face areas, grouped by validated outlet. Require independent capacity
and its reference for every outlet, bound to the roof and layout hashes.
Reject missing, extra, stale or malformed evidence and distinguish a reported
capacity shortfall from missing evidence. Do not lift any drawing readiness
marker until the actual output and its independent reader prove the result.

Scoped implementation: `validate_roof_drainage_hydraulics` returns immutable
per-outlet checks. JSON and DB geometry loaders retain the checked results;
the CAD handoff rejects stale bindings. The source references are required
claims, not external rating verification. No rating, rainfall, downstream
capacity, or sign-off is derived from supplied plan diameters.

- RED before product changes: 8 failed (source dropped or bad input silently
  accepted), `scratch/phase28i-bb02-hydraulic-red.log`.
- Final: 27 passed in 6.43s, `scratch/phase28i-bb02-hydraulic-current.xml`.
  Independent gable projected areas and flow arithmetic; sufficient and
  shortfall cases; missing, foreign, partial, duplicate and malformed inputs;
  CAD handoff rejects a rating after the outlet design changes. Ruff and
  mypy pass. The 1334-file source/dependency/HEAD freeze verified unchanged
  before this note was updated.
- At that checkpoint, printed CAD/PDF capacity readback was open. See the
  subsequent BB02 drawing readback above. Project evidence and both original
  Batch B quality failures remain open. No full regression or deployment.

### BB01 Batch B Declared Facade Source - 2026-11-23

Current evidence after closure of this fixture dependency: 6 scoped PASS and
2 original full quality FAIL in 24.57s (`scratch/phase28i-bb01-complete.xml`).
Earlier whole Batch B module before extending the source with drainage plan:
26 PASS, the same two FAIL (64.06s, `phase28i-bb01-final.xml`). No production
defaults or verifier waivers. The full positives still use the multidisciplinary
fixture and final PASS assertions, not the narrower architecture-only pairing.

- Frozen declared UNIT source has explicit FFLs, independently specified floor
  outlines, 120/150 mm slabs, a 2850 mm wall/underside junction, 220 mm fascia
  and four 600x900 mm openings with a 1050 mm sill and framed profiles.
  Read real DXF geometry in four views, not just marker inventory. Missing
  slab/fascia/frame and wrong junction still emit visible source-gap notes.
- Separate architecture-only A2/DXF pair from the identical facade source
  passes 64 independent checks including paper scale and projected contours.
  Files in `scratch/phase28i-bb01-complete-temp/test_declared_architecture_ele0`.
  The initial full multidisciplinary A2 parity run passed 63 of 64 checks;
  `cad_source_truth` failed on legacy room boundaries, switches and sanitary
  inventory. Room boundaries are now explicit in the enriched fixture.
  Multidisciplinary all-document CAD truth has not been claimed.
- Explicit phased roof layout (two gutters/outlets/flows using real roof faces)
  now passes the drainage plan-geometry criterion with actual editable ink.
  Initial roof readback looked at the wrong zip member and failed; the final
  test selects the actual roof member via the manifest. No renderer change.
- The four facade scorecards now fail only unresolved roof marker/status,
  and the roof card fails only unresolved markers. Both original full tests
  remain RED. Missing evidence is structural members and hydraulic capacity,
  not a cosmetic styling issue. BB02 must authenticate supplied members and
  bind runoff/capacity evidence to the same roof/outlets. The existing
  `sanitary.py` storm flow formula is not an outlet sizing proof. No clearance,
  structural approval or drainage capacity inferred. BB03 must keep absence
  and wrong-source cases red while proving complete-source full positives.
- Matching 1334 file/dependency/HEAD freeze
  `e4e6ac7cc6534aa81c27360d8bbb939e84cbfdf99f1ed6b729bdbfb2954966ff`
  verified after test termination, before docs. Ruff and diff check PASS.
  No native/Cloud/deploy/upload or Ref80 approval.

Previous goal turn was progress: HU19 real API CAD/A2 downloads and targeted
pass after real unframed-source classification RED. Batch B dependencies still
open. Re-read current Goal, AGENTS, Plan, CAD gate and earlier source inventory.
New `phase28i-bb01-source-red.xml`: real DXF export fails the independent
section of the facade test at SOUTH, where neither declared slab exists.
Old Batch B UNIT fixture has no explicit slabs, opening assemblies or roof
trim. Add independently declared coordinates/FFL/profile to the target
positive UNIT cases only; separately verify actual opened DXF four-face ink
and wrong/missing source, keep full local/PDF PASS assertions unchanged.
Leave original roof geometry/structural/hydraulic gaps and their markers
unchanged; do not infer missing engineering from a test fixture.


### HU18-HU19 Current Scoped Parking Closure - 2026-11-23

21/21 original CI03 integration failures now have scoped local repairs in
their respective runs. This is NOT current whole-suite acceptance. HU18:
source solver places new unowned ground-floor parking on the front; preserves
locked positions, derives actual 2800 mm open aperture, retains independently
measured historical 1700 vs 900 mm archive as a negative. 61 focused PASS in
20.56s; current CAD/PDF cross-view proof was not part of that result.

HU19: original necessary-width API reached real CAD download but proved RED
at source joinery classification (165.14s, `phase28i-hu19-evidence-red.xml`).
The initial WinError1225 run never reached code assertions; restarted only
the existing loopback test cluster. Validated source aperture shared by CAD
elevations/sections, A2 PDF, paper contract and independent CAD truth reader.
Both original API targets now PASS127.21s; portal shown without invented
joinery, six malformed source variants rejected, prior jamb corruption and
frontage controls retained. Whole CAD truth 790 checks PASS. Cold reopen of
the actual downloads after type narrowing: six DXFs 0 errors/0 fixes, four
A2 PDF pages; hashes ZIP352c318fdf9b0d8cb9f177224b5e3f3032103346cb70540f18f1c35049e1bb43
and PDFc6f9f4defe619a96acf4417cdaa65b8b058508d62097d8553f336325a4768c3d.
Both files in `scratch/phase28i-hu19-green-temp/test_phase28i_report_actual_pa0`.
1334 files/dependencies/HEAD verified during real API, then freeze ended
before type narrowing; cold reader and mypy6 PASS after type-only edit.
Read-only check of 10 exact HU18/HU19 owned IDs found none remaining.

This proves a preliminary ground-floor source aperture, not vehicle envelope,
door swing clearance elsewhere, street turning, structural or native approval.
UUID relabel is fixed for exterior entry only; full internal opening layout
identity invariance is not claimed. BatchB2 remain RED16.41s at four elevations
and roof. Next BB01-03 underlying source/consumer closure, gate checks,
then one full regression/CI/native/exact-SHA Cloud/live sequence.

### HU19 Parking Cross-View Source Decision - 2026-11-23

Previous execution changed production and has 61 focused PASS including the
two real API parking component cases (HU18 final). This is progress, not a
whole-CAD closure. The actual source has a 2800 mm unframed exterior aperture
against a 1700 mm depicted vehicle. Existing section/elevation CAD and
elevation PDF treat only validated stair passages as intentionally unframed.
A known open vehicle bay is therefore incorrectly classified as missing
joinery even though the floor renderer correctly draws its jambs. Owners:
`draw_section_views`, `draw_elevation_views`, `ElevationGenerator.generate`,
and `cad_truth_gate` opening/section readers. Require a real export RED first.

Accept unframed intent only for validated ground-floor draft source with its
parking/garage owner, exterior frontage host, actual span and provenance.
Any invented frame, swing, wrong owner, foreign floor, nonfinite size or
width/offset drift must fail closed. Keep existing geometric aperture truth,
ordinary missing-joinery warnings and all stair proof checks. No vehicle model,
clearance, structural approval, site maneuver or slope calculation inferred.
Batch B remains independently RED at five auxiliary sheets. Do not relax
its two original assertions. Whole regression and deployment remain open.

### HU18 Parking Root Contract Before Production Edits - 2026-11-18

Execution update BEFORE generic-aperture assembly repair:actual original
parking width/UUID baseline2FAIL3controlPASS12.53s;explicit real twofloor
frontage3FAIL3controlPASS3.94s. After source placement/opening/identity repair,
actual2API PASS17.31s measured front jambs and all new corruption checks.
First API retry own typed-DXFSiteBoundaryInput/dict mismatch2FAIL17.49s is
test setup,not engineeringRED;corrected structured asdict conversion only.
Changed opening/public/parking controls58PASS1FAIL6.86s then revealed a REAL
new integration root:derive_preliminary_openings's final default selection
assigns _PRELIMINARY_DOOR to EVERY non-window including generic openings.
Open vehicle bay must have no invented door/frame/swing. Preserve this RED,
fix the generic type predicate and assert actual API assembly_profile=None;
old earlier actualAPI PASS is not final source proof after this correction.

Previous goal turn PROGRESS:HU16/HU17production repairs+original solar full
realAPI PASS. No process still running now;source freeze ended before docs.
Current original count20/21SCOPED,parking OPEN;full original Goal unchanged.
Read active AGENTS/Goal/current plan/checkpoint,skills already loaded,canonical
current source,docs graph/RAG and parking RCA20261018. CONTEXT_RECEIPT:
BM25ctx_c910913704_0017,ctx_d12371d29b_0005,ctx_5ae2c3fd63_0010;CodeGraph
derive_preliminary_openings returned historical scratch hits,so actual current
src/backend function579/source/public solver inspected directly,not stale hits.

Root ownership before edits:
1.bounded_room_layout._constrain_public_access requires only a pedestrian
 root on ANY exterior edge;stair_room_layout uses same rule. Parking can be
 interior/rear even though site design intent records front at localY0.
2.layout_engine.generate_layout's early valid-pedestrian path does not force
 vehicle frontage reflow;new draft source needs that necessary constraint.
3.opening_layout.derive_preliminary_openings makes pedestrian900mm doors,
 no source vehicle opening. Entry selection sorts UUIDs rather than geometry.
4.materializer must persist an actual open vehicle bay aperture/disclosure,
 not a decorative CAD-only doorway. Current renderer already supports actual
 opening_type=opening with two jambs/no fictitious swing;wall cut uses source.
5.parking reader must measure these actual jambs,not require an ARC/door for
 an open bay. Preserve strict door inventory/threshold/arc checks separately.

Acceptance:R1 new/unowned ground-floor parking contacts canonical local front;
 protected actual source room/door/stair stays fixed,not moved to force PASS.
 R2 actual exterior opening spans available source width less existing edge
 allowance,not an arbitrary3m or symbol shrink. Explicit source preserves
 original wall IDs/geometry/type,source rule/spec and preliminary disclosure;
 no frame/door product,height/swept-path/structural approval invented.
 R3 frontage source passed from actual site layout origin,never WCS north
 guessing;N/E/S/W physical projection remains from common model source.
 R4 semantic entry selection independent of UUID/input order. Positive real
 API must prove actual source/CAD width and front position;reader negatives
 missing/moved/narrow/wrong jambs must reject. Same search/source precision/
 scale budgets. No mocks/suppression/project-specific production conditions.
 R5 existing historical static fixture intentionally contains closed invalid
 parking and MUST remain unchanged. Its old positive width assertion cannot
 become PASS by renderer inventing an opening. After current realAPI repair,
 retain that exact archive as an independently measured explicit negative
 (1700mm depicted/900mm nominal),with fresh realAPI positive still mandatory.
 This is source precondition classification,not waived vehicle acceptance.
 R6 run changed controls/original API first;ONE full remaining closure later.
 Selected vehicle,height,street/driveway/swept path/engineering approval remain
 explicitly unproven,not inferred from a necessary planar width bound.

### HU14-HU17 Scoped Closure - 2026-11-18

Task identity:canonical SCAFFOLD_canvas_detail,Artesia self-review;previous
goal turn NO PROGRESS was revalidated before actual edits. This turn PROGRESS:
new production source carry/crop repairs and original solar actual full API
now PASS. Original CI03integration count20/21SCOPED repaired,1OPEN(parking).
NOT full regression,Ref80/native/CI/Cloud/Goal acceptance. No push/deploy.

Acceptance/evidence matrix:
- R1 HU14 wet-core:original full positive+original impossible small-lot
  rejection2PASS192.29s,unit2PASS2.09s. Only explicit positive scenario site
 100sqwah16x25;programme unchanged. Original50/10x20 rejection preserved with
 independent minimum-profile certificate and full9-table empty rollback.
- R2 HU15setback:positive60sqwah10x24/front7m+original50sqwah10x20/front7m
 rejection2PASS12.16s,unit1PASS2.02s. Own actual stair+independent21.98>21.70
 strip proof. No production site changes/clamps;old spec unchanged.
- R3 HU16initial/revision:realAPI1RED before initial draft gate,then realAPI
 1RED11.45s at422electrical revision. Engine now reuses already-authorized
 bounded centimetre hallway design on empty/unprotected initial programmes.
 SpecService carries only source-owned hallway/profile/dimension records
 when room/site/stair/etc intent unchanged;layout-pattern changes may replan
 unlocked geometry but not dimensions. Electrical-only revision replays full
 saved source geometry EXACT,own old records unchanged/new owner rebound.
 Both realAPI modes+all affected hallway controls31PASS37.06s.
- R4 HU17crop:original solar1FAIL61.84s reached actual CAD staircase crop,
 not old layout failure. Actual diagnostic reproduced partial visible380mm
 vs unchanged UP glyph403.714mm. Power-zone contract now preserves complete
 actual direction landing+0.5mm paper margin and first sufficient standard
 paper at1:50. Direct tiny/blocked/rotated genuinely insufficient crops still
 FAIL,not suppressed. Corrected crop1RED4.00s/paper reader1RED4.09s before
 their repairs;32affected controlsPASS7.83s. Reader accepts larger paper ONLY
 explicit complete power-zone scope/actual floor/source-crop/1:50 policy.
- R5 ORIGINAL full solar now1PASS165.93s at scratch/phase28i-hu17-solar.xml/log.
 All original assertions retained:real Brief/revise/design/Canvas,calculation
 truth/BOQ,4actual Generate/Download files,raw persisted source unchanged,
 CAD truth770checks0errors,package parityPASS,all5sanitary hash/inventory/XY/Z
 negative mutations. Actual ZIP5710cf00a2423bfeda2f0ff5a817c1e8b23e700b7cc232d6443f5701b17319fb;
 independent ezdxf reads6DXFs,all0audit errors/0fixes. Actual saved files
 at -hu17-solar-temp/test_phase28i_complete_source_0,one package only.
- R6 source freeze9ad2c80c...1333files/deps/HEAD verified unchanged after
 terminal32controls+original API+audit,then ENDED before this checkpoint.
 Ruff9/Mypy5PASS,git diff--checkPASS. Read-only exact14owned IDs now absent
 (-hu17-owned-readback.json);no DB deletion/remap/unowned mutations.

Own setup failures retained/classified:initial diagnostic missing local export
 ID;first pure crop test picked unconfigured DB(seed flag missing);first five
 adapter tests mistakenly used an actual ONE-floor fixture with no stairs
 (5FAIL27PASS),not a product defect. Replaced ONLY that test precondition with
 a2700-byte selective extraction of actual solar landings,not dummy geometry
 or another full source copy. Component SHA9ceb298cb097f34c1cb14e3b033a4977b2bce47cb3209ad4a861db4043cd2971,
 source SHA fdf01182d60da5908f3607601107f419be8bd5757392a2dc551baecdefae2ce7.
 Invalid own shell SQL escaping failed read-only before corrected query;not
 an engineering RED. These errors do not count as closed reported defects.

Changed owners:brief_materialization(initial gate/replay owner),spec_service
 (atomic constrained carry),hallway_design_source(header validation/rebind),
 cad_package_contract(source-context/paper admission),cad_truth_gate(explicit
 paper reader),existing hallway/site/stair-crop/RCP control files. No external
 reviews,core mocks/suppression,source geometry/scale/value/routing budgets
 changed to force PASS. No new gallery/hosted run. Original parking access,
 BatchB/source/Ref80/hosted E201/full/native/exact-SHA CI/Cloud/live/PDF-A OPEN.
 Next close real vehicle-frontage/portal root,then ONE full closure after roots.

### HU17 Actual Solar Stair Crop Root Before Edit - 2026-11-18

HU16changed source controls31PASS37.06s including both real API revision
modes;Ruff5/Mypy3PASS. Source/deps/HEAD1332unchanged through tests and original
solar run;freeze fe2e5afa... verified after terminal then ENDED. Solar original
now reaches CAD Generate but1FAIL61.84s at STAIR_CONTEXT_LABEL_NO_CAPACITY;
NOT20/21closed. Keep original -hu16-solar.xml/log full error.

Actual frozen-source diagnostic identifies E-201-Z02 source crop
(1475,8925,8375,16375),actual bottom landing(6275,8355,7275,9355),visible
inset landing height380mm vs measured unchanged UP glyph403.714mm at1:50.
Root:cad_package_contract splits electrical power detail with generic source
windows/density only;it does not protect actual direction landing context.
stair_presentation correctly refuses the incomplete crop;do not relax reader,
hide/shrink/move physical stairs,change scale or waive this failure.

R1 MUST expand only source power-zone windows intersecting actual direction
landings to include that whole landing plus existing0.5mm paper margin.
R2 MUST preserve old crop coverage and unaffected windows,ordered deterministic
output and original1:50;choose first sufficient standard paper if enlarged
context exceeds original paper. No invented landings or increased routing.
R3 MUST retain direct tiny/blocked crop FAIL controls;actual clipped-source
test must prove restored context and unchanged source/glyph. Original full
solar API/Generate/Download/truth still required before counting closure.
Own initial diagnostic lacked required local export ID;setup failure is not
engineering evidence. Corrected same diagnostic uses a disclosed new LOCAL
export ID,not a fabricated persisted API export;source bytes remain unchanged.

### HU16 Revision Provenance RCA Before Repair - 2026-11-17

Previous goal turn only confirmed test cadence: NO PROGRESS, not a completed
repair. Current safe action is the genuine revision RED already retained at
scratch/phase28i-hu16-revision-red.xml/log:1FAIL11.45s. Initial real Brief/run
now succeeds, but electrical-only revise returns422site.layout because
SpecService.revise_spec creates a new spec without copying its structured
program.hallway_design/profile/dimension disclosures. Materializer then tries
the original fixed4m hall; no room-count expansion authorizes another design.

R1 MUST carry only the prior owned hallway/profile/dimension records when all
geometry intent except layout-pattern selection is identical. Electrical/solar/
EV edits may differ; site/program counts/dimensions/stair/other roots may not.
R2 MUST rebind the structured record from its verified old owner to the new
spec atomically; reject foreign records and retain full restore validation.
R3 MUST replay actual prior complete geometry on non-geometric revisions.
An explicit layout-pattern change may replan only unlocked draft geometry,
keeping the recorded profile/hall dimensions and all actual locks/ports.
R4 MUST prove initial/new spec lineage, original geometry exact on electrical
revision, independent room disclosures, and original full solar Generate/
Download/Canvas/calculation/CAD checks. No new budgets or fixture lot growth.
R5 MUST keep stable unrelated tests for the ONE final full closure. Current
19/21SCOPED repairs and2OPEN remain unchanged until original solar passes.

CONTEXT_RECEIPT:AGENTS/Goal/STATE/28I-PLAN,Second Brain,skill routing,
CAD quality/Live Acceptance/Review Packet,Hallway Source RCA read. Canonical
CodeGraph revise_spec points to current spec_service.py/Brief materializer;
historical scratch hits excluded. Graphify routes/docs graph read;BM25 chunks
ctx_db4486526f_0001,ctx_716966f34c_0002,ctx_346c173031_0052 read with source RCA.
No external reviewer/subagent. Source edits restricted to those root owners
and existing hallway/site tests. No running pytest process before edits.

### HU16 Initial Draft Hallway Gate RCA Before Production Edit - 2026-11-17

HU15actual positive7m60sqwah10x24+ORIGINAL7m50sqwah10x20 refusal/9-table
rollback2PASS12.16s;unit1PASS2.02s. Own actual stair lower-bound certificate,
not solver self-assertion. Freeze f60260eb...1332source/deps/HEAD unchanged
after terminal tests then ENDED. Original count19/21SCOPED repaired,2OPEN.

Remaining solar initial2floor4bed3bath50sqwah10x20 source cannot use fixed4m
hall. Correct local-source diagnostic on same2.2x4.08m stair/profile and bounds
5.85x14.85m:extensionFalse infeasible,extensionTrue fits narrow profile with
hall1.2x5.66m. Initial diagnostic own absolute/local reservation mismatch retained
in same small log;that setup error is NOT physical infeasibility evidence.
Correct diagnostic preserves caller source;not actual API/CAD/Cloud proof.

Root:brief_materialization.materialize_brief_to_rooms computes expanding_program
as requested_count>previous_count>0 and uses it as the ONLY hallway-design gate.
Existing residential_site_program/stair_room_layout already supports bounded,
disclosed,centimetre-precision draft hall design while rejecting explicit/locked
hall dimensions. Empty first Brief has no prior rooms,so this valid preliminary
design path is unreachable despite all sizes being unowned defaults.

Repair contract:enable the SAME approved preliminary hallway-design rule for
empty/unprotected initial programme with no recorded profile,or already-approved
expansion. Do not change explicit/locked room/wall/opening/stair geometry,site,
scale or search budgets;record exact dimensions/reason/source spec and recompute
all downstream quantities. New actualAPI RED before code;assert source profile,
public access geometry/disclosures and unchanged replay through non-geometric
spec revision. If revision provenance breaks,fix its root before downstream CAD.
Original solar full CAD/API case still required. No arbitrary source widening.

### HU15 Seven-Metre Setback Positive Precondition RCA Before Edit - 2026-11-17

HU14wet-core original positive+original small-lot negative2PASS192.29s,all
original full CAD/Canvas/calculation/source/parity assertions retained. Two
focused explicit-site/certificate controls PASS2.09s. Only test scenario inputs
changed;no product resizing. Freeze f07fc416...1332files/deps/HEAD verified
unchanged after terminal tests then ENDED. Original count now18/21SCOPED,3OPEN.

For original feasible_setback case,independent optimistic ground-floor strip
proof on approved smallest room profiles PLUS actual frozen stair reservation
2.200x4.080m gives21.98weighted metres required >21.70available in5.85x10.85m.
Actual stair dimensions come from original same3bed2bath default-profile API
source,not a fabricated obstruction. Public contacts/doors/locks are relaxed,
so failure remains physically necessary under fixed-orientation source contract.
Production correctly refuses,no reason to clamp7m or pretend the layout fits.

Repair scope:test explicit positive60sqwah10x24m,retain7m setback and ALL old
unchanged-spec/run-source checks. Its post-revision envelope5.85x14.85 equals
the actual existing feasible50sqwah10x20m/front3m scenario;real API must still
prove it. Add real ORIGINAL50sqwah10x20m/front7m rejection with full before==
after9-table rollback and independent certificate derived from its own actual
stair source. Keep invalid-area/overflow/nonpositive-envelope inputs unchanged.
No product/engineering rule/site input mutation. Current twofloor4bed3bath
and real parking remain OPEN,not covered by this proof or changed fixtures.

### HU14 Four Remaining Original Cases Baseline And Wet-Core Fixture RCA - 2026-11-17

Previous goal turn=PROGRESS(original A-to-G realAPI closed). Current4original
cases rerun ONLY at -hu14-open-red.xml/log:4FAIL15.41s,no whole stable suite.
Actual wet-core onefloor3bed2bath50sqwah10x20 cannot fit5.85x14.85m after sourced
setbacks/walls,even optimistic approved narrow profiles. Existing independent
exact strip certificate and actual original negative API already cover this
same program/site. Source:function test_phase28i_complete_source_brief_variation
hardcodes same50/10x20 positive site for every programme. This is test precondition
error,NOT justification to shrink user rooms/setbacks or silently grow a lot.

Repair scope BEFORE edit:declare site area/width/depth explicitly in scenario
parameters;wet-core positive uses already-established100sqwah16x25m site,
preserving3bed2bath/east/gable/1P/ready/wet_core_left and ALL original exports,
numeric/source/parity/Canvas assertions. Keep original50sqwah10x20 onefloor
3bed2bath real negative API:422site.layout,independent exact certificate and
unchanged empty scene. Real positive full workflow must prove placement;absence
of an infeasibility certificate alone is NOT a fit proof. New parameter contract
checks area consistency and unchanged other scenarios. No production change.

Other3remain genuine OPEN pending RCA:twofloor4bed3bath10x20 stair/public-contact
infeasible;7mfront setback10x20 leaves5.85x10.85m and same solver failure;
parking actual CAD body min width1700mm vs optimistic portal bottleneck900mm.
Parking source currently rear/interior,so a wide decorative door alone is NOT
a root fix;must bind draft vehicle access/placement to actual frontage and keep
locked/old user geometry. Do not change these positive sites/outcomes without
independent source proof. Baseline freeze0f3f3293...1332source/deps/HEAD verified
unchanged after terminal4FAIL,then ENDED before these edits.17/21closed unchanged.

### HU13 Closure Of Original A-to-G - 2026-11-17

Task identity:Phase28I,canonical SCAFFOLD_canvas_detail,Artesia self-review;
no external reviewers/subagents. Original count now17/21SCOPED repaired,4OPEN:
complete-source wet-core/solar,setback,parking. Goal ACTIVE,not full acceptance.
Authority:AGENTS/active28I-PLAN/Goal attachment,Skill Routing,CodeGraph(current
source confirmed despite historical scratch ranking),docs graph/BM25 routes,
CAD quality/verdict/live acceptance and review-packet contracts. Previous goal
turn and this turn both PROGRESS,not a blocked audit or assumed verified wait.

Acceptance/evidence:
- R1 same physical DrawingSet repeats:real no-render API1RED17.95s before fix;
  original A-to-G now1PASS314.33s at -hu13-roundtrip.xml/log,all original
  calculation/quantity/price/rejection/export assertions retained. BOTH CADs
  generated/downloaded;all5SLD/LOAD-SCHEDULE/PIPE-LAYOUT/BOQ-ELEC/CAD semantic
  hash pairs equal,distinct exportIDs. Not whole-file byte equality across runs.
- R2 own provenance must validate,not disappear:reader11RED7controlPASS before
  repair. Frozen actual API inputs ZIP346487B f6bccbc5ddbfb0c07eee887af5ee2ec0d80d46d1c8371ad799e274b86986d4a4;
  JSON87a338f912b6ee6b9e0dba9eed5397ef6c752d30ac3403cea858a94db67f58e3.
  Basis/body,own manifest,frozen floor profiles,run and ALL76device lineage
  digests bind before semantic comparison. New explicit electrical snapshot
  provenance distinguishes profile version;raw lineages/basis hashes remain.
  Foreign/corrupt/missing fields reject;coordinates/loads/wire/labels and
  unrelated design_basis_hash fields remain semantic. No global hash waiver.
- R3 marker-free legacy models retain EXACT old hashes. No archive rewrite or
  reinterpretation. Physical source/engineering rules/scale/routing unchanged.
- R4 proof reader:actual4columns and declared drainage had enumeration drift;
  7genuine mapping RED before repair. Adds actual expected column IDs and
  gutter/outlet/flow targets,not whitelist/filtering. Missing/wrong/duplicate
  entries reject. Damaged provenance returns explicit quality FAIL,not crash.
- R5 whole new unit module/API file registered in CAD/API lanes after CI
  selector1RED; -hu13-closure.xml/log27PASS11.87s,includes all new corruption/
  legacy/source-map controls+selector. Earlier18/19PASS counts overlap,not add.
  Source API1PASS19.58s is a scoped stage,not hosted or final whole regression.

Changed production:drawing_set_model.py validates source binding/adds explicit
provenance/normalizes ONLY validated run-bound device digest;cad_quality.py
reports invalid binding and checks full declared source target inventory.
New test files/fixture and CI selectors plus compact original-case receipts.
Extra per-model basis checksum/source-map work is linear;no solver budgets,
timeouts,clearances or paper/text geometry changes. Ruff7/Mypy2PASS.

Actual delivered CAD reader -hu13-delivered-readback.log terminal0:
ZIP50d7303f9b30f9f217e81a6115fdcbcf544859db72ac98cbde8ae4bfe20f647f,
DrawingSet0131604501745710ed4a16772c6a81d9de8ef6aead80bba628d57577727b8252;
891truth checks+17proof checks PASS/0errors. dxf/floor-1.dxf,A-ARCH,E-ELECTRICAL,
P-SANITARY,S-STRUCTURAL-PRELIM:5real DXFs zero audit errors/fixes. Both actual
delivered models retain distinct own basis hashes/valid own runs while semantic
hash equal. Saved one C ZIP + paired model proof + compact5document receipts;
no duplicate C/G full ZIP galleries. Scope NOT native/Cloud/Ref80 certification.

Freeze09bc2efcb734149f26321deaf07bd1a1e838fdfc476a2d462b946e4d31eb80c7
1332source/dependencies/HEAD unchanged after ALL terminal executions,then ENDED
before checkpoint edits. Earlier2c9a8897...27unit controls freeze unchanged then
ENDED before test-only receipt retention;production and unit sources unchanged
between these. Independent read-only cleanup audit7exact owned IDs absent;
ScenarioF name count0(no broad deletion). No new full/hosted/push/deploy/native/
gallery. Remaining4originals/BatchB/source/Ref80/hosted E201/full/native/exact-SHA
Cloud/live/PDF-A still OPEN. Stable unrelated suites not rerun per user cadence.

### HU13 Focused Same-Spec Source Diagnosis Before Implementation - 2026-11-17

HU13 focused source API now1PASS19.58s/18initial unitPASS. Extended proof-reader
control exposed genuine earlier reader drift:writer _build_source_map emits
columns but cad_quality._drawing_source_target_errors omits them,so actual4
columns falsely fail. The same enumeration also omits explicit roof drainage
gutter/outlet/flow-path entries already produced by the writer. Add source-backed
positive/negative mapping controls BEFORE repairing this reader enumeration;
never filter these entries from source_map. Raw source geometry unchanged.
First frozen post-fix control19PASS1FAIL is this column mismatch,not own test
setup. f4b3ad07...1332source/deps/HEAD unchanged after unit+API terminal then
freeze ENDED before new tests/reader repair. Scope expanded only to this real
proof boundary necessary for current source validation,not new CAD styling.

Actual no-render API RED -hu13-source-red.xml/log1FAIL17.95s. ALL78raw-normalized
differences captured:76device properties.lineage.design_basis_hash plus2floor
profile/source-geometry digests(already explicitly excluded by final hash).
Both own floor/basis/manifests validate and full physical MEP basis is exact.
No other device/fixture/route/geometry/material/value difference observed.

Root repair design BEFORE implementation:only new,validated electrical source
models receive explicit electrical_snapshot_provenance binding in composition.
Bind each materialized lineage digest to recalculated own MEP basis/run and
verified calculator evidence BEFORE semantic normalization;retain raw hashes
and all lineage/status values in delivered model/proof byte hashes. Recognized
binding permits only exact device-lineage basis digest removal from semantic
copy;physical fields and other hash keys remain. Hash reader validates binding
before normalization. Marker-free archives keep original legacy hash algorithm,
so no silent reinterpretation/fake regression pass of old evidence. Corrupt or
foreign lineage must reject even when a caller recalculates semantic hash.
cad_quality must turn invalid binding into explicit FAIL,not uncaught crash.
No unconditional/global design_basis_hash exclusion. Need RED unit cases for
repeat/missing bindings/foreign lineage and physical-change/legacy controls.

Previous goal turn=PROGRESS:real HU12paper fix/15controls/complete actual CAD
891truth checks and downstream actualAPI RED changed next action. No process
is assumed live from that prior receipt. Goal ACTIVE/full original scope intact.

Code path:mep_materializer._lineage stores own design_basis_hash alongside
source_model_hash in persisted MEP properties;exports._build_generator_input
maps actual rows via synchronize_dxf_composition_with_mep;drawing_set_model.
build_drawing_set_model validates source then drawing_set_semantic_hash /
_drawing_semantic_value still hashes nested properties.lineage basis digest.
That digest includes legitimate run-bound floor proofs,as HU11 established.
This is a candidate root,NOT proof the whole DrawingSet differs only there.

Before production edits:add realAPI/PG two-runs same approved3P/Solar/EV spec
test that loads both actual GeneratorInputs and complete DrawingSet models,
validates each own physical basis/evidence,records ALL semantic differences,
and asserts unchanged model hash. This avoids repeating CAD rendering merely
to diagnose upstream model hashing. No mocks/source substitution. Then add
unit corruption controls:foreign/corrupt provenance rejected,physical values
and geometry change semantic hash,raw lineage stays intact. Only after genuine
RED and full difference classification may semantic normalization change.
Acceptance includes actual originalA-to-G later;focused source-model proof is
not full CAD/API/native/Cloud closure. Existing16/21closed count unchanged.

### HU12 Scoped Repair And HU13 New Downstream Boundary - 2026-11-17

User cadence:OPEN failures/direct controls only;ONE full closure after batch.
No stable unrelated suites/full/regression/hosted/deploy were rerun this step.
Current original count remains16/21SCOPED repaired,5OPEN,NOT all-green.

HU12 actual capacity fixture is a34246B extraction of composition+unpatched
rail arguments,not another full export backup. ZIP e13b6cf88dfca4ce57b5b6ff4f1a0dd9d34fbd65130c1d2fb152401fcca4e29b,
JSON505e86ff18cc035283c483ea9ced9e9460662bd5e2fdc5ef16559d78a76b4d30.
Initial RED also had own rounded295.5expectation;correct exact295.504285714
then -hu12-capacity-red-corrected.xml/log2genuineFAIL12PASS4.04s proves
insufficient243.8mm rails and missing reader paper scope BEFORE production fix.
First post-fix14PASS1FAIL was own guessed pitch constant,not product failure;
replaced with independent prior-font formula. -hu12-capacity-final15PASS5.14s.

cad_font_profile.cad_callout_vertical_metrics shares EXACT prior envelopes
with renderer and contract. cad_package_contract._rcp_linked_overview_policy
chooses first standard paper after footer reservation without source/font/
scale-selection/route-budget changes. This is capacity admission,NOT proof of
actual routing;unchanged placer/router still enforces final per-source constraints.
cad_truth_gate.expected_sheet_paper_contract narrowly admits linked uncropped
same-floor RCP overview with details;legend/link reader uses declared dimensions.
Whole new module registered in CAD lane. Ruff6/Mypy4PASS.

-hu12-current-export.log terminal0:actual original failing source SHA
5da3d8bdf6f3f08082480160c7f04c9d5fbeeffaaeae212404bcdd3649cb9ca2
generates full package0a8a8a831c75bf065f9147c4283204772b753d97c40c9526fd9a7ee0eda121c3.
Separate saved-CAD reader -hu12-delivery-readback.log PASS891checks/0errors;
E101declared A2/all11room detail links. Not native/Cloud/Ref80 proof.

-hu12-roundtrip.xml/log terminal1,1FAIL322.83s:both C/G CADs now generate;
SLD/LOAD-SCHEDULE/PIPE-LAYOUT/BOQ-ELEC repeat hashes pass;FLR-PLAN-DXF
semantic drawing hash FAIL. Exact diagnostic:
$.composition.devices[0].properties.lineage.design_basis_hash:
66ce11abfa16f624cd35fe8c86fadbc5f7f1120cde98d6f3effefaa34eabd290 !=
421d938b0324fa69350b7d56c79f92ff7b02a72af30cb9861dcc9e826a154ae2.
HU13 OPEN hypothesis:run-bound MEP floor-proof digest propagated into physical
semantic hash. Relevant drawing_set_model.drawing_set_semantic_hash /
_drawing_semantic_value and materialized device lineage. First-difference is
NOT proof that only one field differs. Need whole actual C/G metadata/models,
validated each-own basis/proof and geometry/value mutation controls BEFORE
implementation. Do not globally exclude design_basis_hash or waive this RED.

HU11 basic offline -hu11-basic-offline-current.log terminal0 verifies same4
saved download hashes,all original final wall/source/audit assertions and5
corruptions(hash/missing hash/missing fixture/XY/added false Z) rejected. Scope
OFFLINE saved actual delivery,NOT fresh whole API/native/Cloud. Own first
offline dict-vs-attribute reader mistake corrected;terminal API RED preserved.

Final freeze237d81f10057eee16f771fe7b1300dd643c628c9a4be74a8535b6baf8c1fa42c
1329files/dependencies/HEAD unchanged after ALL terminal executions,then ENDED
before checkpoint edits. Earlier a97f53cd...freeze also unchanged/ENDED before
own pitch-test repair. Exact interrupted own project cleanup verified from
source-readback ID/owner/name/timestamp,deleted ONLY1leftover;no broad cleanup.
No new full CI,push,deploy,native,gallery or Goal completion claim.

### HU12 Remaining Actual Roundtrip Rail Capacity Diagnosis - 2026-11-17

Root located BEFORE implementation:cad_package_contract._electrical_contract
creates linked RCP details but keeps its overview on A3 without checking the
remaining mixed room/device label envelopes after footer reservation. Actual
unpatched exception-frame capture has11two-line room labels+29compact codes,
135.9mm viewport height/7mm gutters. Canonical envelopes8.784285714/4.237142857mm
plus2mm inter-label gaps require295.5mm across two rails vs243.8mm available:
impossible before routing. Source switch is Utility Room RCP,not sanitary.
Repair contract:shared canonical label metrics,standard-paper preflight after
legend reservation,then unchanged actual routing/clearance checks. Independent
reader must recognize ONLY linked same-floor uncropped RCP overview scope and
use its declared standard dimensions,not hardcoded A3. Keep A3 when sufficient;
preserve source geometry,fonts,scale-selection rules and route budgets. RED
tests first on compact extraction of actual composition/captured arguments;
no redundant full stable reruns. Capture freeze70a8fc3f...1327files verified
unchanged after terminal capture;ENDED before these edits.

-hu11-final-roundtrip1FAIL90.34s now PASSES original C/D/G calculations/BOQ,
validated source and semantic-repeat assertions,but fails real CAD generation
for source switch45307c58-2aec-5c88-a9b9-59810042b3b8 with no collision-free
paper-space callout rail. Source input captured before all exports at
-hu11-final-roundtrip-temp/test_phase28h_api_db_roundtrip0/source-input.json.
No A-to-G PASS claim;overall original16/21SCOPED repaired,5OPEN unchanged.
Observe exact sheet/actual rail arguments BEFORE paper-capacity repair. Extend
existing unpatched exception-frame capture to include layout_sanitary_paper_
callouts parameters;no sys.settrace,core monkeypatch or fake outputs. Keep
approved paper expansion/simple orderly patterns ahead of shrinking/suppressing
labels or raising route budgets.1327source/deps/HEAD unchanged against70a8fc3f...
then freeze ENDED after terminal API before diagnostic tool/doc edits.

### HU11 Same-Spec Semantic Repeat RCA Diagnosis Before Repair - 2026-11-17

Reader baseline4FAIL5PASS includes one own Property-wrapping assertion error;
genuine semantic/manifest-validation/missing-CAD-selector3RED remain. Actual
same-source fixtures preserve hashes3e36c186...ZIP/1f69ad00...raw JSON239587B/
3218034B. -hu11-current10PASS4.35s validates whole actual floor/profile/basis
and each own manifest,exact physical basis equality before semantic comparison;
rehashed voltage/foreign-run profile/valid foreign manifest and real numeric/
quantity mutations still reject/change digest. Whole module added to CAD lane.
No production basis/profile/evidence hash changed. Freeze0eef48ea...1327source/
deps/HEAD unchanged after terminal unit and actual basicAPI then ENDED before
one-line mutation-fixture repair.

-hu11-basic-api1FAIL111.12s is own negative mutation setup:optional z_mm absent,
not a production issue. ALL4actual files generated/downloaded,source reload
proof/CAD truth/persisted bytes-metadata/package parity/source binding pass
before mutation5KeyError. Preserve this RED receipt honestly. Fix mutation
to ADD false z when missing(vs index absent key),then validate all5damaged
saved actual model cases offline plus final pure file assertions;do NOT
re-Generate stable whole upstream merely for this mutator. Full fresh API
closure remains pending final batch,not relabelled as passing. Next original
A-to-G real API must still reach every artifact/determinism assertion.

Actual -hu11-semantic-red1FAIL captures both source records. Recursive readback:
electrical differs ONLY calculation_evidence_manifest.design_basis_hash and
manifest_hash;Solar differs0fields. Whole MEP basis differs7paths:its digest
plus2copies of each floor profile's design_run_id/profile_sha256/
source_geometry_sha256. These floor proof digests intentionally bind the exact
run;they must NOT be overwritten or made run-independent. Actual original
floor validators,own MEP basis hashes and both electrical manifest validators
PASS before any normalization. Existing drawing_set semantic contract already
separates those run-bound floor digests from physical geometry.

Root is old test _semantic_result_hash includes full evidence fingerprints
while claiming to exclude persistence association. Fix TEST contract only:
first validate actual C/G own run/spec/profile/basis/evidence bindings;compare
ALL physical MEP basis fields after stripping ONLY the3validated nested
floor-proof association fields. Keep all source geometry/IDs/units/rules/values.
Then verify each evidence manifest and exclude ONLY its2run-bound fingerprints
from engineering-result semantic digest. No generic UUID/hash/date filtering,
no production basis/profile hash change,old immutable outputs unchanged.
Keep actual original C/G32bit-free JSON as one compressed immutable regression
fixture,no new gallery. Genuine old semantic digest RED and missing CAD-selector
RED must precede test-hash repair. Geometry/number/provenance mutations must
still reject/change the result. Retry original API through every export check.

After actual EV ownership repair,A-to-G now reaches C/D/G numeric/BOQ checks
but fails original unchanged same-spec semantic result hash:hu10-final-roundtrip
1FAIL33.72s. This is NOT A-to-G PASS or merely Deploy remaining. Do not drop
the hash or generically strip IDs/timestamps. Capture both ACTUAL C/G run/
calculation/BOQ values before unchanged hash assertion and report exact first
electrical/Solar difference. Determine whether actual engineering/quantities
changed or only explicitly identified run lineage differs;prove any accepted
identity mapping against actual API run/spec/source,not a project special case.
Only then add mutation controls/repair proper layer. Source/deps/HEAD1324
unchanged against6b06159e...after terminal execution,then freeze ENDED before
diagnostic capture addition. Basic final-source binding retry is still pending
after the separate loader-clock-only reader correction. Runtime unchanged here.

### HU10 Actual E101 North Target And Derived EV Ownership RCA - 2026-11-17

Final controls23PASS48.12s at -hu10-final-controls.xml/log include entire
north-cross-space module,capacity/policy controls and unchanged original scalar
28.4kWh/connected-demand invariance controls. ffc00ffe...1324unchanged then
freeze ENDED;only A-to-G diagnostic source capture added before next freeze.
Actual derived/explicit/missing-parking API3PASS27.78s at -hu10-final-ev-api.
Explicit3pole7kW selection retained;missing source409 and0MEP rows,no fake room.
Ruff changed roots PASS/Mypy3production modules PASS(correct root pyproject;
first command had nonexistent mypy.ini,own setup error only).

-hu10-final-basic-api1FAIL125.83s AFTER actual Generate/Download of all4files:
new whole-input reader wrongly compared service-loader generated_at clocks.
house_source_ledger._ledger_hash explicitly excludes generated_at and
build_house_manifest recreates its generated_at too. Do NOT change engineering
hashes/source values to resolve this test-only false positive. Compare ALL
other input fields/hashes exactly,validate just those2ISO-aware loader clocks
monotonically and retain them in small source-reload-proof. Independent offline
actual package/PIPE trace readback already matches5fixtures/15routes/hash
2887653954e2467d4ed6a992193fb4bb13de171582b4bc5cb045b3f7ef9dea53;
this is NOT completed API/persisted-input/full parity test. f4685824...1324
verified unchanged after all executions terminal then freeze ENDED before
reader-only fix. No production/runtime/dependency change in this last reader
step. Retry pending original A-to-G and changed basic binding to terminal;
do not repeat stable23controls or price/migration tests.

Actual roots RED2FAIL at -hu10-roots-red.xml/log:north14.4mm2 overlaps actual
immutable schematic target;real derived-EV API500/persisted missing-owner error.
Freeze0ff56f01...1324unchanged then ENDED before production changes. North
packer now reserves visible/clipped schematic target bounds without moving
source symbols. First EV change incorrectly required parking in the scalar
calculator too. Existing installed-Solar/EV energy control genuinely FAILs
(-hu10-scalar-regression.xml/log1FAIL10.22s);do not edit its expected28.4kWh.
Correct layer boundary:calculator preserves sizing with ownership needs_data
when no unambiguous parking exists;MEP persistence rejects missing actual
owner with NEEDS_ENGINEER_INPUT/409,not arbitrary room or generic500. Explicit
EV source remains selected by user;positive explicit test now requests3poles
explicitly rather than assuming every explicit7kW charger on3P is3pole.

-hu10-current execution lost process/PG during host interruption,no finalXML/
terminal receipt:INCOMPLETE,NOT PASS. Partial basic package exists,not full
four-export/parity proof. Sources/deps/HEAD1324verified against75affa4f...
after authoritative process/PG checks,then freeze ENDED. Existing portable
Postgres restart initially omitted explicit port and logged inside data dir;
owned new server stopped before restarting with55439/external log. These are
own environment recovery errors,not Neon failure or engineering RED. No new
cluster or unowned project deletion. Retry pending targeted controls only.

HU09 actual basic source replay reproduces E101-R06 static failure with ZERO
A*expansions,not budget exhaustion. Existing unpatched capture records actual
3requests and failed-sheet-context.dxf. First switch anchor221.666,205.556mm
is inside obstacle14[221.2,199.424857,224.8,213.224857]paper mm. Readback proves
this is whole WCS_NORTH group,NOT dimension text or electrical wire. Root:
discipline_dxf_package._fit_paper_north_to_plotted_text reserves only glyphs;
it can relocate/retain north across actual source symbols,then
_collect_callout_routing_ink correctly blocks that arrow. Do NOT ignore arrow,
move switch or change scale/budgets. Add actual immutable CAD mutation RED:
north overlapping a real schematic target must relocate rigidly,keeping ALL
model tags/viewport/direction/size unchanged. Include actual symbol bounds in
the existing finite north packing occupancy,with identical visibility/clipping
rules. Retain old text/grid tests;retry exact failed Generate and actual API.

A-to-G diagnostic -hu10-api-error.xml/log1FAIL20.54s uses public list API to
read failed run:result_summary.error=ELECTRICAL_SPATIAL_OWNER_NEEDS_DATA.
Root:orchestrator._calculate_electrical derives EV Charger from has_ev but
attaches no room IDs/spatial placement;strict mep_materializer._electrical_owner
correctly refuses arbitrary ownership. EV must be preliminarily associated
with actual unique parking source,not a random room or fabricated exterior
coordinate. Add real API/DB RED for derived EV and direct selected-circuit
source readback. Then derive room/floor owner from the unique real parking
room,record rule/provenance/engineer-review status;absent/ambiguous parking
must demand explicit location via NEEDS_ENGINEER_INPUT,not500 or fake data.
Explicit room-selected EV and pump/stair ownership invariants stay unchanged.

Both diagnostic executions terminal;1324source/deps/HEAD unchanged against
8afc4474...then freeze ENDED before RED tests. Capture tool does not replace
core calls. A few ad-hoc inspection commands used wrong DXF/import attributes
and are diagnosis tooling errors,not engineering RED. No production repair
until each new actual RED is observed. One original price case has now passed
all original assertions;overall16of21SCOPED repaired,5originalOPEN,PLUS basic
E101failure/source-binding acceptance newly exposed,not full current green.

### HU09 Positive Workflow Capacity And Unpatched Source Proof RCA - 2026-11-17

Execution:-hu09-red.xml/log3FAIL2PASS includes an own incomplete certificate
search(zero-weight subsets missing),not product regression. After allowing
zero weights,the actual unchanged fixture/policy RED is2FAIL3PASS2.33s at
-hu09-red-corrected. Sources/deps/HEAD verified unchanged then freeze ENDED
before fixture/policy repair. -hu09-current.xml/log2FAIL8PASS68.54s:5capacity/
policy controls,2actual original-site fail-closed cases and original price
mutation now PASS all downstream quantity/circuit/price/export assertions.
Original A-to-G still FAIL at Scenario C actual500;basic source-binding
integration now exposes actual E101-R06 static leader failure before delivery.
Do NOT claim A-to-G or delivered binding proved.1324source/deps/HEAD unchanged
against023253e5...then freeze ENDED before diagnostic/test updates.
Next inspect persisted failed-run error through real list API(no calculator
patch)and replay exact retained basic source via existing exception-context
capture tool;diagnose these actual stages before another production change.

HU07 remains2API FAIL after fixing area inconsistency:12x16m after actual
3/2/2/2setbacks and0.15m wall inset leaves7.85x10.85m. Even the smallest
approved fixed-orientation program for onefloor2bed1bath has six large rooms
(parking,living,kitchen,dining,2beds),all widths>7.85/3;their total lengths
22.7m exceed2*10.85=21.7m. This is an independent necessary packing bound,
not solver timeout. Later A-to-G onefloor3bed3bath minimum88.72m2 exceeds
85.1725m2 before any access constraints. The positive workflow fixture cannot
test Solar/price/export behavior on that infeasible source.

Before changing fixture,add exact rational strip-bound oracle and run positive
fixture capacity RED alongside core-patch policy RED. Enumerate all feasible
horizontal room subsets;integer weights bound maximum load in any slice.
Integrate weighted room lengths and compare to slice capacity*plot depth.
A positive certificate proves infeasible;absence is NOT feasibility proof.
Use the actual room-program builder plus independently approved minimum profile
dimensions,not production solver results or fabricated engineering outputs.
Preserve original48sqwah12x16 and50sqwah10x20onefloor3bed2bath as actual API
negative cases:explicit422/site.layout,all finite profiles attempted,full scene
unchanged/no spec/geometry published,independent certificate from real rejected
program. Change ONLY the positive test Brief to an explicit100sqwah16x25m
(already used by expanded-source acceptance),keeping all room/program/Solar/
price/full export assertions. Verify exact declared site in the resulting run.
This does not change product profiles,source user land,solver budget or any
negative outcome. Success requires ALL original downstream checks to execute.

Existing complete-source test observe_generator monkeypatch is prohibited even
though it calls the actual generator. Remove it,not its source/hash coverage.
Read actual downloaded package model and every sanitary row source-model hash,
compare PIPE-LAYOUT metadata/full sanitary trace against real pre-export
source model,then re-read DB input and require exact unchanged source. Existing
complete CAD truth and persisted-export byte/metadata/parity checks stay.
Add direct source-policy regression and actual retained-output mutation controls
for mismatched/missing source hashes/coordinates;not call-spy or mock proof.
Rerun changed source-binding integration on one actual feasible variation;
two remaining infeasible variations are NOT silently reclassified/closed here.

### HU06-HU08 Targeted Execution Checkpoint - 2026-11-17

CURRENT:15of original21CI03integration failures have SCOPED repairs;6remain
OPEN. These are different targeted runs,NOT fresh full-suite/Cloud acceptance.
Follow user cadence:close OPEN roots and direct changed-code controls first;
ONE full current regression/CI/native/deploy/live closure after the batch.

HU06 original2real API RED19.71s before replacing stale profile/area literals
with an independent approved-profile/dimensional/polygon/Decimal oracle.
Immutable recorded source11rooms125.5all/66.5ground is checked;7real source
mutations reject omitted/duplicate/drifted/misowned/overlapping geometry.
Reader8PASS2.41s;original2API+whole CAD selector3PASS128.99s at
scratch/phase28i-hu06-current.xml/log. Actual full Generate/Download/package,
PDF coverage and power/truth assertions reached. Quantity scope is complete
ROOM inventory,not slab/regulatory GFA. Source/package receipts remain in
-hu06-current-temp,not a new gallery. Freeze1fe13f0f...1323files/deps/HEAD
unchanged until terminal verification then ENDED. No production repair here.

HU07 original2API plus fixture-area/selector4RED8.66s proved contradictory
50sqwah/12x16m positive fixture. Corrected test-only area48sqwah;production
clarification unchanged. -hu07-current.xml/log2FAIL3PASS14.85s:area guard,
selector and original real conflict/correction PASS;original A-to-G/price
cases still FAIL at actual bounded room placement. They are NOT closed.
Freeze629eae64...1324unchanged then ENDED. Next independently prove whether
approved fixed-orientation program can fit usable bounds before changing any
positive fixture/outcome. Never silently enlarge user land/shrink/rotate rooms
or treat a solver refusal as success. Preserve full workflow coverage.

HU08 original migration1RED11.52s exposed valid twofloor roomless stair facts;
production downgrade protection is correct. Positive compatibility now uses
an explicit actual onefloor Brief plus actual user-selected kitchen pump;
ALL three tables must have real room ownership BEFORE downgrade. Unchanged
twofloor case must refuse lossy downgrade. New temporary database on existing
loopback server bootstrapped through actual Alembic030 and seeds,not stubs.
-hu08-current.xml/log2PASS14.61s:actual downgrade->NOT NULL->upgrade;refusal
retains schema. All fields/rows retained,positive52loads/52circuits/65placements
and negative18/18/79. Scope is actual migration functions in rollback
transactions,NOT remote deployment/full Alembic deployment proof.
Freeze10d6dd30...1324files/deps/HEAD verified unchanged after terminal tests,
then ENDED before this checkpoint. Ruff9changed test/helper/CI files PASS.

Own setup errors retained once:empty DB before Alembic caused2setupERROR
(-hu08-setup-error.xml/log),not engineering RED. First Alembic invocation
used wrong cwd(script_location=.),then correct migrations cwd bootstrapped
successfully(-hu08-database-migrated.log). A shell containment check initially
assumed an already existing basetemp;it did not exist. Corrected stop-on-error
check verified its absolute scratch path and absence before actual pytest.
No unsafe deletion occurred. After terminal tests temporary DB had0projects/
0other sessions;dropped ONLY scaffold_28i_migration_hu08_20261117 and verified
absent. Original DB retained old roomless19loads/19circuits/10placements from
two preexisting projects;not erased to make downgrade pass. Read-only exact
6owned IDs audited0remaining at -hu08-owned-cleanup.json;this is not a global
cleanup audit or a claim all historic test data is owned.

Remaining6original cases:complete_source_brief_variation[one-floor-wet-core,
two-floor-solar],price_book_mutation,api_db_roundtrip_a_to_g,
site_validation_revision[feasible_setback],parking_depicted_portal_bound
[necessary_vehicle_width]. Also OPEN:BatchB2/source/Ref80/raw/full/native/
hosted E201/exact-SHA Cloud/live/PDF-A. Existing complete-source integration
uses pass-through monkeypatch on core generators:explicit policy forbids even
observational core patching. Replace it with actual artifact/source-lineage
readback while preserving all sanitary-hash checks before final acceptance;
do NOT simply drop assertions. No new push/deploy/native/gallery;HEAD c26b508.

### HU08 Migration Positive Preconditions RCA Before Repair - 2026-11-17

Original migration_roundtrip uses twofloor source with explicitly room-selected
pump and one-light/outlet per circuit. That does not make ALL facts room-owned:
actual stair lighting legitimately adds roomless floor-owned load/circuit/
placements. Migration030 deliberately refuses NOT NULL downgrade while ANY
roomless facts remain. Do NOT assign fake room FKs,delete facts,disable the
guard or weaken production migration. First add read-only full electrical
inventory/null counts to the original failing test and reproduce actual RED.
Then use an explicitly ONEfloor real Brief for the positive all-room-owned
compatibility scenario(its original purpose),keeping the actual user-selected
pump room and one-light/outlet circuits. Assert ALL source rows have room
ownership before actual downgrade/upgrade and ALL rows/fields retained after.
Keep/rerun unchanged TWO-floor lossy-refusal scenario with actual stair/site
facts,unchanged schema and complete source rows. Both are real API/Postgres/
actual migration functions inside rollback transactions,not remote deployment.
Never call a refused migration a successful downgrade.

Fresh original RED1FAIL11.52s(-hu08-migration-red). Owned source counts1load/
1circuit/4placements roomless;global refusal counts20/20/14. Read-only SQL
after owned cleanup proves19/19/10belong to two existing projects created6Nov/
15Nov,NOT this turn's owned projects. DO NOT delete or remap those facts.
Use one temporary owned database on the SAME isolated loopback test server,
created empty and bootstrapped by actual migrations/seeds,not cloned/stubbed
tables/data or a new PostgreSQL cluster. This is necessary test isolation,
not a Neon outage or removal of genuine downgrade protection. Run positive
all-room-owned and unchanged twofloor refusal cases there;retain full row/
nullability equality proofs,then drop ONLY that exact newly owned database
after all executions/connections are terminal. Original DB/data untouched.

### HU07 Positive Brief Fixture RCA Before Repair - 2026-11-17

Two remaining original API failures(A-to-G and price-book mutation)use
_create_brief_spec's default _BASE_BRIEF:50sqwah with12x16m=192m2=48sqwah.
The helper follows it with only yes,which must NOT resolve this source conflict.
Existing real conflict-correction test explicitly proves50/12x16 stays pending
until land48 plus confirm;product fail-closed behavior is correct. Do not
change production to accept contradictory areas or infer user intent.
Observe current original2API RED and new exact Decimal fixture-area guard RED.
Correct ONLY the positive default fixture to48sqwah,keeping12x16m/all other
requested features. Preserve original50/12x16 negative/correction workflow and
rerun it beside original2positive cases through ALL original downstream asserts.
Add actual run source48/12/16 lineage assertion. This is test-input repair,
not a change to user projects or generic helper auto-confirm semantics.

### HU06 Profile And Area Oracle RCA Before Repair - 2026-11-17

Remaining9CI03cases include original compact API and site-bounds artifacts.
Current unit profile tests and SITE_LAYOUT_BOUNDS_20261019 finite-profile table
already require narrow_v1(2.8x4living/2.8x3.5bed) where source/public-contact
constraints reject compact_v1. Old integration test hardcodes compact_v1,
3x3.5bed,53ground/93.26GFA;artifacts hardcodes66.5ground despite its real
PDF/source-ring oracle measuring53. DO NOT just replace constants with new
observed literals or accept any profile/area. First capture full actual run/
calculation/disclosure BEFORE unchanged old asserts and reproduce original2RED.
Then compare disclosed profile against independently recorded approved profile
dimensions,ALL DB/source room dimensions and boundary polygon areas,unique
identities/nonoverlap,source-ground union vs PDF vectors,and exact Decimal
room-inventory sum vs calculated total/GFA. This is room-inventory quantity,
not complete floor/slab GFA or regulatory approval. Existing source topology,
setback,wall,roof,notes and actual Generate/Download/power-truth assertions stay.
New geometry mutations must reject omitted/duplicated/overlapping/dimension-
drifted room sources. No production layout/calculation repair inferred from
these two stale expectations;seven-metre/infeasible/parking/migration/Brief
roots remain separate. Full current suite still deferred until remaining roots.

### HU05 Physical PDF Scale Bar RCA Before Repair - 2026-11-17

HU04 final A1 plotted-page inspection exposes an existing scale defect:
FloorPlanPDFGenerator._draw_scale_bar uses constant SCALE_BAR_LENGTH_MM=100
but prints per-floor drawing_scale. At actual1:100 its5m bar depicts10m.
This is NOT a0.1percent cosmetic waiver. Add actual ReportLab->MuPDF paper-
vector tests at all7supported denominators,observe real RED,then use
5000model mm/drawing_scale for paper width. Preserve model dimensions,plot
scale,title/numbers and all CAD bytes;do not broaden document layout work.
Whole CAD lane must select the physical ruler test. Rerun only these new
controls and actual A1 final PDF/A/arrow/page proof,not stable full CAD again.

HU05 RED7FAIL1PASS4.76s:all6non50denominators expose fixed100mm bar,and whole
CAD selector missing. After actual formula/selector repair:6PASS3FAIL7.32s;
remaining ruler errors0.0027..0.0061model mm are ReportLab's low-precision
rectangle serialization,NOT another engineering-scale error or a reason to
repeat full CAD. Retain exact serialized-vector assertion and use existing
PDFPathObject10decimal source-path idiom for the5ruler rectangles. MuPDF
float32 ink is separately bounded to0.0001paper mm. No assertion waiver.

HU05 final8PASS4.21s at -hu05-ruler-final.xml/log (7supported scales+whole CAD
selector). Final actual A1 test1PASS5.42s at -hu05-a1-delivered.xml/log:
both pages' serialized5m bars measured against their actual drawing_scales,
actual north-vector/page inventory and pinned veraPDF1.30.4 PDF/A-2b pass.
Final1321files/deps/HEAD unchanged against0f814d74...then freeze ENDED before
checkpoint edits. Ruff16changed files/Mypy11changed production files PASS.
Only floor_plan_pdf_generator changed in production since HU04 complete CAD
proof;all CAD producer hashes/deps/HEAD unchanged. Do not rerun that stable
complete CAD merely for this isolated PDF ruler change. Current A1 first page
visually inspected;new bar is50paper mm at1:100,not100mm. Existing document
layout/details/footprint gaps are NOT declared fixed by orientation or PDF/A.

### HU04 Shared Frontage Frame RCA Before Production Repair - 2026-11-17

Previous turn was PROGRESS:HU03 corrected independently proven datum/contour
oracle and exposed the original18Oct180degree compass failure on4real API
cases. Current source still places entry/access/utilities at localY0;site
setbacks/layout use that same physical side. DO NOT move these coordinates.
Root owners: drawing_conventions.north_arrow_rotation_deg assumes+Y FRONT;
ElevationFacade.title assumes NORTH=FRONT;build_cad_package_contract uses a
second orientation-only rotation table. Final discipline projector applies
that contract clockwise then replaces source north with WCS+Y,so flipping
only source glyphs would leave final exported geometry wrong. PDF A1/A2/X3
also have independent arrow/title paths and must consume the same derived
frame,not contradict corrected CAD.

Repair contract:derive primary source frontage from actual access-containing
road edge (or the only sourced road),using polygon winding for outward normal.
Resolve north-local angle and local-to-WCS clockwise angle from this normal
and frozen requested compass bearing. Feed this one immutable derived frame
to source north/site/floor views,facade role/bearing and package rotation.
Never choose among conflicting roads/access edges or malformed source silently.
No-site/no-road legacy inputs retain explicit legacy+Y provenance;do not
claim surveyed frontage. Record frame basis/edge/vector in package contract.
Use numeric bearing for non45degree facades rather than a false compass label.
Source snapshot/model hash,coordinates,dimensions/calculations remain exact.
Before code,prove actual recorded-source contract rotation RED and ambiguous
frontage rejection RED;original4API compass RED remains root evidence. Then
run only affected controls/original4API and one full actual package readback,
not repeated stable/full suites. Whole final regression stays batched.

HU04 execution receipts:
- Initial6FAIL5.60s(-hu04-frontage-red)contains5INVALID_UNIT_SETUP failures:
  retained pre-export input has no export_id,so contract preflight stops before
  geometry. Added deterministic UNIT-only export identity;no engineering value
  or source fixture changed. One missing whole-CAD selector is genuine.
- Corrected6FAIL5.86s(-hu04-frontage-red-corrected):four actual access normals
  rotate opposite requested WCS compass,ambiguous access roads not rejected,
  missing whole CAD selector.1319files/deps/HEAD verified then freeze ENDED.
- Shared immutable DrawingOrientation derives primary source edge/outward
  normal/north angle/clockwise WCS rotation. Existing localY0 entry,utilities,
  setbacks/layout and ALL source coordinates remain unchanged. CAD source
  north/site/floor,four facade roles,package projection and A1/A2/X3 consume
  that frame. Contract records local_front_vector/frontage_edge/basis. Missing
  physical frontage retains explicit legacy+Y basis,not surveyed-front proof.
- Focused34PASS13.13s(-hu04-frontage-focused),including four old recorded
  frontage positives,all source-datum/contour negatives and new WCS/winding/
  edge/ambiguity controls/whole CAD selectors. Original4real API orientation
  cases PASS32.43s(-hu04-frontage-api);exact owned4projects0 via independent
  read-only SQL. Not a complete downloaded API/native/Cloud proof.
- New independent final-DXF reader measures actual boundary/road/access WCS
  normals against declared compass,not contract rotation alone. Five actual
  saved-DXF positive/rotation/missing-road/missing-access/wrong-compass controls
  PASS6.39s(-hu04-delivery-reader). Whole CAD lane selects complete new module.
- First actual full export(-hu04-complete-package)1FAIL107.77s reaches source/
  model/100percent truth/frontage PASS then our stale5file count fails on actual
  six files. Replace that NEW assertion with independent source floor/A/E/P/S
  inventory;do not remove structural output or weaken actual file checks.
- Next -hu04-closure:3PASS1FAIL112.54s. Actual complete6DXFs source/model and
  physical WCS frontage truth PASS,AC1024/mm and ALL6audits0errors/0fixes. Source
  is immutable actual retained generator input with UNIT export identity,NOT
  a fresh API download. A1two-page and A2four-page orientation/PDF-A2b pass.
  X3 fails at NEW test setup:raw dict GeometryData,not runtime typed DTO.
- Restore X3 via existing captured_pdf_source full-value-asserting adapter;
  -hu04-site-pdf1PASS5.78s,real X3 arrow/physical road direction/PDF-A2b. No core
  calculation/generator/cloud mock. A1/A2/X3first pages visually inspected;
  ALL7pages logically checked,not all seven visual/native approval. A1 ruler
  defect discovered during that inspection is separately closed by HU05 above.
- Freezes d18913fe/e66da595/eb73a7c4/d6deccc8 verified unchanged through terminal
  executions,then ENDED before next edits. No new full regression,hosted run,
  push/deploy/native/gallery. Current remote remains c26b508/old CI03FAIL.

Current original21integration failures:8prior+4orientation=12SCOPED repairs,
9old cases OPEN;NOT a new full-suite result. BatchB2/source/Ref80/hosted E201/
native/exact-SHA Cloud/live/full PDF-A remain. Full raw-reference comparisons
must now independently account for legitimate shared-frame WCS projection and
facade/north changes,not allowlist arbitrary geometry or falsify old archives.

### HU03 Orientation Reader RCA Before Repair - 2026-11-17

Four original CI03 cardinal-orientation API failures stop at5950vs5800mm
facade datum. report_orientation_cad.verify_orientation_controls derives
bounds ONLY from wall centrelines,while elevation_facades includes actual
footprint/floor_plate_source exterior. Its wall oracle also assumes full
rectangles despite source depth-visible contours. Renderer and independent
cad_truth_gate source-arrangement reader already support those sources.
Repair the test handoff/oracle,not source geometry or expected150mm literals.
Use validated actual floor-profile coordinates for the datum and reuse the
independent depth-ray cell reader,NOT rendering elevation_facades. Require
all source-visible wall rings exactly once with true floor/view/coordinates;
deleted/duplicate/shifted/wrong-floor contours and shortened datum must fail.
First add recorded real-source positives/negatives and whole-CAD-lane guard,
observe RED,then repair and rerun only these controls and original4API cases.
No full stable-suite rerun until the approved combined closure checkpoint.

HU03 executed RED:10FAIL9.22s at hu03-orientation-red.xml/log. Nine new
geometry/mutation cases stop at5950vs5800 BEFORE mutation;one missing whole
CAD selector. Source1318files/deps/HEAD unchanged,freeze30179e02...ENDED.
After the independent datum/contour reader and selector repair,the affected
orientation family is15PASS8FAIL12.35s. All geometry/mutation controls pass;
four existing service frontage asserts and four new positives that additionally
asserted frontage alignment expose the separate compass defect. Original4API
cases also FAIL30.90s at180degrees,not the datum. Retain full API traceback.
Source1318unchanged,freeze69ad175d...ENDED before next edit. No production
orientation repair or closure of any of these4original failures is claimed.

Read PHASE28I_ORIENTATION_RED_20261018.md and SITE_FRONTAGE_REPAIR_20261019:
this is an OLD OPEN engine/source-frame root,not a new first occurrence.
_site_design_intent uses localY0 for entry/access/utilities;facade.title,
north_arrow_rotation_deg and the package coordinate frame assume local+Y
FRONT. Canonical API orientation propagates correctly;do not repair the spec
adapter or flip a glyph in isolation. Next root subtask MUST reconcile actual
primary frontage/entry normal,site/setback/layout/facade roles and shared local-
to-WCS rotation together,with independent cardinal/angular/cross-sheet proofs.
Keep source coordinates,dimensions,engineering values and immutable old runs.

Narrow the NEW datum test to its stated source-projection responsibility only;
it must not duplicate the original frontage gate. Existing4service and4API
compass assertions remain unchanged/RED. This is no compass waiver or claim
that historical inputs align. Only new datum/contour/selector controls need
the next scoped run;full regression remains deferred per user cadence.

HU03 final focused10PASS7.34s at scratch/phase28i-hu03-datum-final.xml/log:
four actual datum/contour positives,five actual deletion/duplication/translation/
wrong-floor/short-datum negatives,and whole-CAD-module selector. Ruff4files and
diff-check PASS.1318files/deps/HEAD unchanged against0ada70d3...freeze,execution
terminal then ENDED before checkpoint edits. Exact4API owned projects0 via
independent read-only SQL. Original4API remainFAIL;13old cases remain,not9.
No full rerun/new hosted/deploy/native/gallery or product frame fix.

### CI03 Terminal Hosted Evidence And RT02 Investigation - 2026-11-17

Coherent13file CI02+RT01 candidate committed/pushed c26b50852e6f41766448054a224895ed4240208b
on existing PR115,not main. Actual CI Required43957604301 FAILURE;actual checkout
0214d1b023dcdc0218741b09bd172b4616759142 is PR MERGE,not branch. Explicit CAD/API
43957610907 exact branch CANCELLED after four25minute job timeouts. Required
unit4 also exceeded30minutes. Actual job annotations retained;do not call a
timeout PASS or restart solely because local gh watch handles expired.

28compact JSON/JUnit pairs downloaded once,no generated galleries/backups.
Independent scratch/phase28i-ci03-hosted-audit.json retains FAIL_RELEASE_NOT_READY:
- Semantic COMPLETE1756inventory:1754PASS/2original BatchBFAIL;no setupERROR/SKIP.
  The old optional-null helper failures are closed at this hosted source.
- Integration COMPLETE138inventory:117PASS/21FAIL;receipts now upload INSIDE
  checkout,unlike CI01. All original assertions retained. One previous failure
  did not reproduce;that is NOT proof its root was repaired.
- Unit7/8receipts:2103PASS/32setupERROR,missing group4/304nodes;NOT full result.
  Setup errors share actual E20164s path_expansion exhaustion across five groups,
  972242..1063475states;RT01 local success is NOT stable hosted closure.
- CAD4/8receipts:2122PASS,missing groups1/2/3/8;API1/4receipts18PASS,missing1/2/3.
  NO full CAD/API PASS. Configured Docker/font diagnostics excluded by scope,
  not skipped test cases. Canary quick43957604489 SUCCESS does NOT cover CAD.
- All28receipts share source f8848fef6df1f08400d3f0aee72caccff841419254c6bcc58864f7c19d1b052f
  and dependencies1421ea6832fbeded6e3ab8f2ed9445b8234a7e55e14e2b6430f8fc1b104674da.
  CD skipped,no deploy/native/Cloud/new gallery. Lane counts overlap,not additive.

All actual executions terminal/no owned watch process;1317local source/dependency
files plus HEAD unchanged against ci03 freeze cc2072fc...;freeze ENDED BEFORE
these checkpoints/new tests. Original Goal/Ref80/scale/values/PDF-A remain OPEN.

RT02 diagnostic first:no production change or timing/state allowance. Captured
45request joint replay must preserve ALL5901preferred routes and all source/
options;the prior hint-only microprofile is not an A* profile. Observe actual
path/collision/index/cache work under unchanged64s/3.8M;retain full traceback,
scope profiling overhead honestly,and derive deterministic work RED before
another engine repair. Source owner:orthogonal_annotation_route search loop,
clear_grid_edge/clear_edge/parallel geometry;exact dominant cause UNPROVEN yet.

Integration dependency RCA before helper repairs:report_rcp_cad.render_actual_rcp
omits actual stair_sources while real export passes them;its independent reader
also omits roomless same/cross-floor stair controls. report_sanitary_cad hardcodes
four sheet IDs despite generated zone pagination. Compact locked-source tests
raise Decimal HTTP error-response encoding errors before reaching unchanged protection asserts.
These are helper contracts,NOT permission to weaken product validation or skip
source inventories. Counter/door and vehicle-access failures remain separate
physical candidates;Brief/layout/orientation/profile/migration roots still OPEN.

RT02 initial observation:scratch/phase28i-rt02-joint-profile.json/.pstats/.log,
exit1 retained,ALL45requests/5901preferred routes/options restored exactly.
This OLD captured joint instance reaches2attempt planning failure at220058
states (no timer exhaustion),28A*calls/11.52s instrumented. Largest inline
work:search loop2.80s,clear_edge1.53s,min/max1.59s,candidate conflicts0.84s,
circle predicate0.74s. This is NOT the current exporter64s failure;do not
misrepresent it as RED of that current throughput defect or invent a root.
Next capture/profile the real current generate path before engine changes.

RT02 CURRENT real Generate observation now retained at
scratch/phase28i-rt02-export-profile.json/.pstats/.log,exit1. Same immutable source
and exact reference export ID;actual DXFGenerator.generate reproduces E201
path_expansion64.000s at1051931/3800000states. ALL45current joint requests and
the failing single-route options are captured through the wrapped exception
cause chain. First collector followed only the wrapper traceback (0frames);
fixed diagnostic cause traversal then reran ENTIRE Generate,not product logic.
Current result/source-before-after equality is verified. No successful ZIP,
test/Cloud PASS or unprofiled speed claim from this observation.

Actual profile:268A*calls/51.82s instrumented;prior caller read identifies
180static-rail calls (~31.87s in first full profile),33completed-fixed-path
calls (~15.97s),55plan-fixed-landing calls (~3.16s). clear_edge1.378M calls/
23.94s cumulative. Candidate scoring elsewhere invokes _segment_bbox_intersects
16.846M times/32.15s cumulative,mostly score_position;do not attribute ALL of
this to the64s sheet timer without phase-local evidence. These nested times
overlap and MUST NOT be summed. Fixed bounds/geometry/source/clearance/time/
states unchanged. Profiling overhead changes elapsed time and failure position.

Next RT02 owner:measure_annotation_rail_travel and route_orthogonal_annotation
exact static paths/visibility work. Prove deterministic redundant-work RED on
the captured CURRENT geometry BEFORE any engine fix;retain routing quality,
raw/source proofs and full regression. Do not add search/job time to hide it.
Freeze06557699...1317files/HEAD unchanged through both actual full diagnostic
executions;all owned processes terminal,freeze ENDED before this checkpoint.

RT02 next repair contract BEFORE code:route_orthogonal_annotation always builds
and searches a visibility grid even for one legal source and a directly aligned
unblocked target. Static four-rail measurement repeatedly asks such subproblems.
A clear zero-bend segment is the unique compact shortest route for ONE source;
it requires no heap expansion. Add real retained hint first-leg work RED while
asserting exact original returned endpoints/source/closed obstacle predicates.
Only shortcut a nonzero horizontal/vertical segment after ALL existing bounds,
source entry/tail/protected legs/circle/parallel checks. Multiple-source and
nonaxial/blocked problems must retain existing A* ordering. No new time/states/
coordinate normalization or route-clearance waiver. Full current exporter and
hosted proof still required even if deterministic subproblem work improves.

RT02 RED:scratch/phase28i-rt02-axis-red.xml/log,1FAIL5.55s BEFORE engine repair.
All39retained real clear first legs already return exact original endpoints,
but expand44..90+visibility states each. After the guarded one-source axial
shortcut:31focused source-outline controls PASS4.17s;latest4axis/rectangle/
circle/parallel ink controls PASS3.76s,all39legs ZERO expansions. Direct return
still checks real sheet deadline;no budget,geometry or tolerance changed.
Ruff2files PASS. This is scoped work reduction,not current exporter/Cloud PASS.

Newest user cadence approval2026-11-17:focus OPEN failures and direct change
controls;do not rerun stable unrelated modules after each fix. Batch remaining
repairs,then ONE full current regression/CI/deploy/native/live closure sequence.
Keep all original acceptance/RED-first/source/Ref80/PDF-A requirements. Next
run ONLY original failed-source replay to check full5DXF/source invariants,
not another588test rerun. Remaining21integration/BatchB/source gaps stay OPEN.

RT02 original failed-source replay1PASS217.12s at scratch/phase28i-rt02-replay.xml/
log. Actual complete5DXFs/3model-calculation-standards proofs and second-generation
per-file BYTErepeat retained. No wholeZIP/Cloud/stable throughput claim. Freeze
019483ac...1317files/deps/HEAD verified unchanged after terminal execution,then
ENDED before HU01 tests/helper changes. No new full regression dispatched.

HU01 RCA BEFORE helper repair:actual captured twofloor80device source contains
one stair source/four roomless stair lights/switches. Real exporter passes
DXFCompositionInput.stair_sources (computed plural/legacy property);the partial
RCP helper drops it. Its independent oracle also restricts controls to room
owners,omitting samefloor stair edges and crossfloor continuation notes. Add
captured-source render/readback and actual removed/retargeted-stair negatives,
then pass source through and assert ALL local edges AND continuation identities/
text/floors. Never relax _rcp_devices_for_floor or drop stair devices. Whole
report_rcp_source service module also absent from CAD lane;coverage RED first.

HU01 local RED3FAIL5.33s at scratch/phase28i-hu01-rcp-red.xml/log:two explicit
actual stair-source handoff calls rejected by helper signature and whole reader
module missing from CAD lane. Original hosted4RCP failures are separate genuine
RCP_STAIR_FLOOR_SOURCE_CONFLICT inside the omitted-source call,not setup/network.
Repair passes unchanged stair source through helper/API call site;independent
oracle now requires ALL samefloor room+stair edges AND exact crossfloor notes,
IDs,labels,target floors,position,circuit/group/shaft/hash scope. Added whole
reader module to CAD lane,not a filtered selector. Removed local stair edge,
missing/retargeted real continuation negatives included. Focused new6PASS;
old stable unrelated modules deliberately not rerun per latest user cadence.
Next original4real API failures plus original2locked-source cases,not full suite.

HU01 actual real API/DB targeted6case execution:scratch/phase28i-hu01-api.xml/log,
4PASS/2FAIL34.34s. All original RCP control_identity/dimension_clearance/curved/
dashed cases now pass with actual same/crossfloor stair source and stronger
saved-DXF oracle. Both original locked-source failures reproduce Decimal JSON
error-response TypeError,not a proved protected-source mutation. Preserve complete
traces;schema/calculator/guard assertions unchanged. Local PG had no listener/
server;started existing isolated data directory on loopback55439,not Neon.
Freeze1be72fbb...1317source/deps/HEAD unchanged through terminal run,then ENDED
before locked-source followup. Full trace corrects earlier incomplete diagnosis:
this is NOT the test report. app/errors/handlers.http_exception_handler passes
raw exc.detail to JSONResponse;source_stairs has SQL Decimal coordinates.
scene() already canonicalizes its report. A tentative report-only default=str
edit was removed without a run because it cannot fix the actual cause. The
unused e61c7deb...freeze verified unchanged then ENDED before transport tests.
Fix shared structured-error encoding using FastAPI's encoder with Decimal text
to retain exact diagnostic values;no calculations/source geometry change.
Original before==after and422guard assertions remain. Add direct handler RED
then rerun ONLY the two original real API failures,not already green RCP cases.

HU01 encoding RED2FAIL0.83s at -hu01-encoding-red.xml/log before shared handler
repair. Pure handler transport controls include nested Decimal and UUID (first
JSON failure UUID);the original actual API2RED specifically prove SQL Decimal.
FastAPI jsonable_encoder now handles structured HTTP errors with Decimal:str,
preserving exact precision and leaving caller source objects untouched. Current
two transport controls pass;legacy string-error branch/validation/calculations
unchanged. Removed report-only edit;original locked test code/assertions exact.

HU01 final targeted locked API2PASS8.31s at -hu01-locked-current.xml/log;
both original engineer_wall/verified_room now receive422NEEDS_CLARIFICATION
and assert entire persisted scene before==after. No report/test assertion edits.
Freeze9bbd0e32...1318files/deps/HEAD unchanged through terminal check,then ENDED.
RCP4prior real API scoped PASS remains valid for unchanged rendering/reader;
not relabelled as same-source full API result after encoder change. Six of the
original21hosted failures have scoped repairs;remaining15not rerun or waived.
No full CI/deploy dispatched per approved batching policy. Other old source/
Ref80/native/full/Cloud requirements remain. Independent owned-only loopback
SQL readback8projects remaining0 at scratch/phase28i-hu01-owned-cleanup.json.

HU02 RCA BEFORE edits:report_sanitary_cad.render_actual_sanitary_plan_component
and integration caller require exactly P201/P202/P211/P212. Real sanitary
contract chooses zero or several50scale zone pages from actual source bounds
and paper capacity. Old four-ID expectation blocks BOTH original checks before
rendering any current output. Replace only fixed page count with COMPLETE
contract inventory plus independent source-floor overview IDs and ALL source
fixture label IDs per overview;check every generated plan/zone,not four names.
Keep actual glyph bounds/monochrome/pattern assertions and saved source parity.

HU02 first actual2case rerun28.66s FAIL in NEW reader:ezdxf Layouts has no
has_entry method. This is Artesia's helper API mistake,NOT a product RED or
PASS. Original current XML/log retained until bounded rerun;use existing
document.layout(name).name API instead. ef9e36c1...1318source/deps/HEAD unchanged
and execution terminal,freeze ENDED before reader-only correction. Complete
current component already generated;do not infer label/pipe acceptance yet.

HU02 corrected actual2case API/DB/component rerun2PASS28.18s at
scratch/phase28i-hu02-sanitary-current.xml/log. BOTH original glyph-overlap and
monochrome pipe cases now inspect ALL5actual sheets P201/P211/P212/P202/P213,
not just old four. Independent source-floor fixture label inventory5+4=9 exact;
all own glyph bounds clear,all5sheet CW/DR/VT physical patterns/weights distinct
as required. Each original case also proves removed-sheet and removed-fixture-
name corruption is rejected. Actual saved DXFs/manifests/source readbacks remain
in its owned temp;LOCAL real API source -> partial P component,NOT downloaded
whole export/native/Cloud. No product geometry/calculation/quantity edits HU02.
Wrong new reader API traceback preserved ONCE as -hu02-reader-api-error.xml/log,
not a fake engineering RED;bounded owned temp reused after containment check.
Independent owned-only DB readback4old/current projects remaining0 at
-hu02-owned-cleanup.json. Final96707bbb...1318source/deps/HEAD unchanged until
execution/audit terminal,freeze ENDED before checkpoints/type annotation only.

Current batch:RT02 deterministic routing work+original raw/source replay and
HU01/02 targeted old API failure closures,NOT whole current regression. Eight
original21integration FAILs have scoped repairs;13old cases still unexecuted/
unresolved,plus hosted E201 stability/missing full groups/BatchB/source/Ref80/
native/exact-SHA Cloud/live remain. No new commit/push/deploy or full-suite run;
follow user-approved focused cadence then ONE final full closure sequence.

### RT01 Actual Hint Predicate And Interval Work RCA - 2026-11-17

CURRENT RT01 SCOPED LOCAL RESULT:WHOLE10affected modules588PASS715.49s,
0FAIL/ERROR/SKIP;scratch/phase28i-rt01-current.xml/log. Fresh-process original
failed-source node separately1PASS257.61s at -rt01-cold.xml/log;this node and
focused4controls OVERLAP588,not additive. Complete5DXFs and3model/calculation/
standards proofs pass raw/source checks and actual second-generation BYTErepeat.
Cold ZIP2748fb9d50a738315b370880141deaa45cf848a4478d83e873abc9bc76baf981;
outer-ZIP-byte repeat is NOT claimed.

Real PostgreSQL/Brief/run/Generate/Download original WHOLE4case API family:
4PASS530.18s at scratch/phase28i-rt01-api.xml/log. Onefloor,twofloor,canonical
basic,protected expanded4bed/3bath source all retained. Independent cold saved
byte audit:scratch/inspect_phase28i_rt01_delivery.py ->-rt01-api-cold.json/log,
22AC1024/mm DXFs0audit errors/fixes;ALL delivered floor/profile/room/wall/
opening/device fields exact against external captured source by ID (array
ordering independent),all critical readbacks bound to actual downloaded ZIP
hash/export identity. All4owned projects independently absent. This is REAL
LOCAL API,NOT manual UI/native/Cloud. Existing isolated PG55439 recovered WAL
after host shutdown and is healthy;not a Neon/production outage or a test RED.

Current original BatchB2full-positive assertions STILL FAIL21.34s at
scratch/phase28i-rt01-batchb.xml/log. Refreshed25row matrix exit1/qualityFAIL/
truthPASS,LOCAL_DECLARED_PROBE only;truth does NOT override full quality.
Original22integration failures/source/Ref80/full/native/exact-SHA CI/deploy/
Cloud/live remain required. No new images/gallery/human-edit approval.
Ruff5PASS/Actionlint3workflowsPASS/backendMypy254PASS. All owned executions
terminal;original71dedbdb...1317source/dependency freeze verified unchanged
through cold/API/negative/matrix checks,then ENDED BEFORE checkpoint edits.
Next:coherent CI02+RT01 branch candidate commit/push,actual hosted terminal
proof under unchanged64s/3800000states;no main merge or CD on known failures.

Previous CI02 turn is PROGRESS:actual full hosted diagnosis and262affected
localPASS after two dependency fixes;not full Goal acceptance. No execution
freeze active before RT01. Read original CI12setupERROR full XML traces;two
real64s exhausted historical replays reach horizontal hint preparation after
959087/3800000states. Do not increase time/states,change geometry or skip nodes.

Actual retained source e5d282f5...fixture,45requests/111anchors,profiled WITHOUT
replacing core logic:319returned hints,exact complete-output SHA256
c7891cca7565387e9b5b53bc5dff7c9bd2c97f08aa611413286bd21f00716572.
scratch/profile_phase28i_actual_hint_work.py and -rt01-hint-baseline.stdout.log.
The latter is original mixed dependency-loader/profile STDOUT,not JSON;renamed
without changing its bytes after format inspection. stderr remains .log.
111FixedInkIndex constructions/40unique static contexts,16590interval union
builds;6.80s instrumented hints,NOT full routing/runtime acceptance or a proven
single cause for64s. clear_hint spends work proving path simplicity/source
outline before the exact static ink predicate can reject blocked paths.
Per-object/per-search axis caches also repeatedly sort identical immutable
interval tuples across contexts. Both functions are pure geometry predicates;
results need not change to eliminate duplicate work.

Root owners BEFORE implementation:
- orthogonal_annotation_route.horizontal_landing_route_hints.clear_hint:
  exact fixed-ink pruning must precede more expensive path-shape/source tests.
- orthogonal_annotation_route._axis_interval_index and its hint/A* callers:
  bounded immutable interval-union memoization,full tuple key/no rounding;
  retain the existing Sequence API and exact closed/tiny-gap semantics. No
  global source-ID/project cache or budget relaxation.

Acceptance:actual-source deterministic work RED first (unnecessary simplicity
checks/repeated sorting),then byte-identical319hint outputs and independent
naive physical ink checks. Whole routing/actual raw replay/current controls,
unchanged source/dependency freeze and saved-CAD proof required. Cold/warm,
mutable-sequence/custom-clearance/nextafter-gap/cache-bound controls must reject
wrong cache ownership or coordinate normalization. Actual64s closure requires
original real replay AND later hosted execution,not just a faster microprofile.
All22integration/BatchB/source/Ref80/native/exact-SHA Cloud/Goal gates remain.

RT01 deterministic actual-source RED:scratch/phase28i-rt01-hint-red.xml/log,
2FAIL22.33s BEFORE product changes. Same319hint SHA matches the frozen baseline.
Observed53762simple checks versus1282exact-ink-clear paths,and16590sorts for
511distinct interval inputs. This measures duplicate work,not a simulated
clock/geometry replacement. Implement fixed-ink-first pruning and bounded
2048entry pure interval-union cache with immutable snapshots of Sequence input;
keep complete float endpoints and original output ordering/shape. Additional
actual-source cold/warm/mutable input/nextafter/tiny-gap/eviction controls must
retain naive membership and ensure no translated source reuses another union.

Focused RT01 after repair:scratch/phase28i-rt01-hint-focused.xml/log,4PASS14.47s.
Same complete319hint SHA;simple checks1426==exact-ink-clear1426,sorts514for514
distinct inputs. Extra closed-interval queries reflect earlier exact-ink pruning,
NOT changed returned geometry. Real cold/warm/mutable-source/nextafter/2048entry
eviction controls pass. No timer/state/coordinate/scale/source edits. This is
verified work reduction,NOT yet original whole replay or hosted timeout closure.

RT01 resume:the first cold replay was forcibly stopped by Artesia's stale pause
handling AFTER the user had reactivated the Goal. This was an execution-control
mistake,not an engineering failure or PASS. Original session60860 exited1,no
terminal JUnit;partial ZIP is NOT acceptance. All owned processes confirmed
absent and original71dedbdb...1317file/dependency freeze verified unchanged.
User reactivated again;Goal confirmed ACTIVE. Retry the ENTIRE original node
under the same unchanged source,not partial-output reuse. Reuse its owned
scratch baseline/output paths only after absolute-path containment check;
no duplicate backup sets and no runtime/test/CI/dependency edits during retry.

### CI02 Terminal Hosted RCA And Dependency Repair - 2026-11-17

CURRENT CI02 SCOPED RESULT:whole6affected modules262PASS916.27s,0FAIL/ERROR/
SKIP,actual registered PDFs/archive/workbook/DXF/consumer mutations,not just
the3new controls. scratch/phase28i-ci02-dependency-current.xml/log. Genuine
RED2FAIL/1PASS5.23s remains at -red.xml/log. Actionlint3workflows/Ruff3PASS.
Exact workflow-style invocation FROM src/backend,root-relative output,now
writes JSON and XML INSIDE checkout/scratch/phase28i-ci02-integration-output.
Its receipt has138collected/17assigned/ZERO events/collect_only true/exit0,
source unchanged;NOT integration execution or PASS. Final source/dependency
freeze4f7013c0d7e49926967e2960441ba0e2ed172c5199f9b0e934e1952724a0b5c4,
1317files verified unchanged through all checks,all actual processes terminal,
then freeze ENDED BEFORE checkpoint edits. One nonblocking py-spy sample during
the long execution observed ezdxf.ascii_tags_loader,not a stopped process or
proof of a single bottleneck. No production model,fixture,budget,geometry,
scale or engineering assertion changed in CI02. New helper/CI changes remain
local,not a second hosted result. Original source/Ref80/full/native/exact-SHA
Cloud/live/Goal requirements remain OPEN;no deploy or new native/gallery.

Previous turn PROGRESS:coherent122file candidate committed/pushed36ff87ee9e82,
then actual GitHub CI Required43900405927 and explicit CAD canary43900454449
completed FAILURE. All jobs terminal before further source/test/CI edits.
Missing local watch handle does not mean interrupted tests:GitHub is terminal.
No production deploy;trigger-cd SKIPPED. Keep full Goal ACTIVE,not complete.

Actual compact JSON/JUnit downloaded once to scratch/phase28i-ci01-hosted-receipts;
full independent inventory/identity/source audit is
scratch/phase28i-ci01-hosted-audit.json (exit1,FAIL_RELEASE_NOT_READY). Unit:
2423PASS/12setupERROR;semantic1638PASS/31FAIL/85setupERROR;CAD4119PASS/29FAIL/
85setupERROR;API72PASS across ALL4groups. NO skipped test cases. Each of those
four suite assignments is an exact disjoint union of its full inventory.
Counts overlap between lanes,NOT additive. Integration terminal8job logs:
116PASS/22FAIL,138cases total,but JSON/JUnit upload absent;do not claim complete
phase/inventory proof for that lane. Whole regression remains FAIL.

CI Required receipts identify actual PR merge cb00dd6d...,NOT branch36ff87ee...;
manual CAD/API receipts identify exact branch36ff87ee.... BOTH source fingerprint
5ed70b78490eaea7c72b27d7f396bc32f8b78f5a7d4ea7ac3e49015187ee6fdd and dependency
fingerprint79a8f392662714e01ca110e7e78c8552fa3606c3960b002a9a3d660469629bbc agree.
Do not relabel PR merge execution as exact-branch SHA or hosted API as deployed
Cloud/browser/native proof. Actual GitHub runner names recorded by job API.

Confirmed RCA BEFORE repair:
1. Integration receipt output path in ci-required.yml is ../../scratch while
   cad_shards.run deliberately changes cwd to repo root BEFORE resolving its
   output. Existing unit/semantic use root-relative scratch. New integration
   path therefore writes /home/runner/work/scratch,not checkout/scratch,and all
  8uploads fail. Correct workflow/root-relative contract,not runner semantics;
   add configuration RED tying run output to exact upload JSON/XML paths.
2. BB02B added optional RoofPlane.roof_plane_id/drainage_layout=None. The
   test-only captured_pdf_source helper asserts asdict equals historical JSON
   with neither key. Independent direct dataclass read proves EXACTLY these
   two added null fields,ALL captured source fields unchanged. Preserve fixture
   bytes and all original values;bounded expectation migration only for absent
   optional-null keys. Never erase supplied IDs/layouts or weaken production
   source validation. Add actual legacy/non-null/deep-copy regression controls
   and prove RED before changing the helper;rerun original consumers.
3. Unit12ERROR share two real64s annotation budget exhaustion events in
   test_phase28i_actual_routing_work historical generated-archive fixture:
   horizontal_hint_generation/opposite_hint,959087/3800000states. This is real
   unresolved throughput,not a skip or a reason to increase engineering budget.
4. Original BatchB full-positive2FAIL remain. Integration22FAIL must each be
   investigated:4site-layout infeasibility,2Brief site-area confirmation,
  4facade baseline5950vs5800,1compact profile identity,2locked-source Decimal
   JSON serialization,1electrical ownership migration rollback,1counter/door
   overlap,1parking900mm portal versus1700mm depicted car,2sanitary readback,
  4RCP_STAIR_FLOOR_SOURCE_CONFLICT. Failures can share roots;classify before
   product/expected-side fixes. Full traces remain in eight exact hosted logs.

CI02 acceptance:configuration/helper RED first;repair only their proven roots,
retain all source/scale/routing/geometry/full-positive assertions,then rerun
whole affected modules and actual consumers. Preserve old FAIL receipts and
remaining issues in place;no broad-green,Ref80,native,deploy or Goal closure.

CI02 genuine RED before repairs:scratch/phase28i-ci02-dependency-red.xml/log,
2FAIL/1PASS5.23s. Exact output-vs-upload path assertion fails (root-relative
runner writes D:/scratch instead of checkout/scratch);legacy actual capture
fails only on added null roof fields. Explicit non-null actual-roof layout
control already PASSES and must stay preserved. No DB connection needed;
local55439currently has no listener,not a Neon outage or an engineering RED.
Repair:workflow output now follows existing root-relative runner contract;
helper compares every original field plus ONLY absent optional null roof
keys. Original fixture bytes and production models/budgets are unchanged.

### CI01 Coherent Candidate And Complete Hosted Integration - 2026-11-16

CURRENT CI01 LOCAL CHECKPOINT:configuration RED2FAIL/2PASS1.86s before the
integration matrix/complete-receipt gate;whole current CI module104PASS22.04s,
0FAIL/ERROR/SKIP. Receipts:scratch/phase28i-hosted-integration-routing-red and
-current.xml/log. All8 real local collections cover the identical138node
inventory with assignments18/18/17/17/17/17/17/17,exact disjoint union,unchanged
source and ZERO execution events. Independent receipt:
scratch/phase28i-ci-integration-collection-audit.json. Collection is NOT PASS.

Frontend whole19files/167testsPASS46.04s;lint,type-check,build and final
format-check exit0. Initial42file format failure retained;standard formatter
changed trivia/line endings only,independent67file TypeScript source/type and
compiled runtime ASTs unchanged. Do not claim42functional fixes. Backend Ruff
and Mypy254files exit0;Actionlint1.7.12 accepts all3modified workflows. Candidate
inventory initially122files/10095957bytes/0secret-pattern findings,NOT a
complete secret audit or release proof;refresh after final authority/graph edits.
Existing PR115 head remains edde6a48...at this checkpoint. No new commit,push,
hosted execution or deploy yet. Keep all original BatchB/source/Ref80/full/
native/exact-SHA Cloud/live gates OPEN. Next:coherent branch commit/push and
actual terminal hosted diagnostics;never dispatch CD on this known-FAIL set.

Previous BB02B turn is verified progress. Full Goal remains ACTIVE;BatchB2FAIL
and source/Ref80/full/native/Cloud gates are not waived. Next action is the
required broad diagnostic against a coherent candidate,not another narrow
green counter. PR115 is open on codex/phase28-engineer-ready-cad;current head
edde6a48...is older than these uncommitted fixes. CI Required runs on PR pushes.
Its CD dispatcher explicitly requires successful push/main;this branch push
does NOT authorize a merge,CD dispatch or production deployment.

Current execution topology before edits:unit/semantic each have8partitions and
complete receipt audits,but integration runs the ENTIRE tree serially with a
15minute job ceiling and no complete-phase receipt gate. This is a diagnosed
execution/coverage asymmetry,NOT a newly proven product or hosted timeout.
Use the existing immutable-shard executor for the whole integration directory,
8groups/maxparallel8/failfastfalse,independent Postgres services/dynamic ports,
and complete setup/call/teardown/identity/source/dependency audit. Preserve all
nodes and underlying engineering/routing budgets. 30minute job ceiling matches
the existing whole-suite workers,not a calculation budget increase.

Write configuration/inventory RED before wiring it. Upload only JSON/JUnit
receipts,2day retention,not generated temporary CAD/PDF directories. Independent
integration auditor is a required convergence dependency and cannot accept
missing/failed/skipped/collect-only/mixed-source receipts. Its artifacts use an
integration-specific prefix,not the existing python-unit/semantic namespace.

Candidate assembly MUST include every changed production dependency,real test
reader,PDF-A asset/license,CI helper/action and current authority docs. Exclude
scratch histories/caches/native dumps/unrelated files. Self-review and cheap
local/static checks before normal branch commit/push;no forced update or main
push. Inspect actual GitHub jobs/runner identities/logs/terminal results,not
configured wiring as execution. Known FAIL remains FAIL;do not dispatch CD or
claim hosted/live/Goal PASS from a merely submitted run.

### BB02B Shared Roof Drainage Delivery RCA - 2026-11-16

SCOPED LOCAL closure;full Goal remains ACTIVE/FAIL_RELEASE_NOT_READY.

| Requirement / Root Owner | Actual Evidence | Result / Boundary |
|---|---|---|
|JSON and direct DB roof adapters:geometry_loader|RoofPlane now carries explicit roof_plane_id/drainage_layout with independent copies;original raw legacy properties checked before safe_float|Same source units/ID/layout;no generated layout or silent historical migration|
|Shared source:roof_drainage_model.validate_roof_drainage_layout|Exact nonempty legacy outlet inventories checked in mm and m;reject conflicting/duplicate/missing/malformed source|Empty/missing legacy defaults are not competing explicit designs|
|Actual A7:RoofPlanGenerator|Shared source validator,all supplied gutter/flow vectors and physical outlet diameters at actual declared scale;source trace in metadata and diameter notes|Plan only;hydraulic/structural/source gaps remain visible,not approval|
|Original source/consumer RED|`scratch/phase28i-roof-drainage-delivery-red.xml/log`:3FAIL5.88s before product changes|Lost layout,missing PDF gutter vector,accepted contradictory legacy source|
|Real API RED|`scratch/phase28i-roof-drainage-delivery-api-red.xml/log`:1FAIL15.62s|Actual Brief/DB/run retains layout,PDF adapter loses it;not setup/network failure|
|Raw numeric and CI RED|`scratch/phase28i-roof-drainage-delivery-reader-ci-red.xml/log`:2FAIL7.94s|Coercible but invalid legacy source and missing whole CAD module;registered entire new unit/API modules|
|Whole affected9modules|`scratch/phase28i-roof-drainage-delivery-final.xml/log`:447PASS570.79s,0FAIL/ERROR/SKIP|Entire roof/presentation/adapter/snapshot/source/host/CI modules,not full registered regression|
|Actual API after reporting correction|`scratch/phase28i-roof-drainage-delivery-api-current.xml/log`:1PASS132.72s|Real owned editable design input,Brief/run,JSON and direct DB adapters,PDF+CAD Generate/Download;project/spec/run/export/metadata identity asserted|
|Stronger actual visibility negative|`scratch/phase28i-roof-drainage-visibility-red.xml/log`:1FAIL5.90s before reader repair|Saved PDF circle changed to white on white was falsely accepted;now darkness/opacity required for actual vectors/circles|
|Current entire new unit+CI modules|`scratch/phase28i-roof-drainage-delivery-ci-final.xml/log`:115PASS29.92s,0FAIL/ERROR/SKIP|13source/vector/legacy/removed-or-white ink cases plus whole CI controls;overlaps447,NOT additive|
|Cold actual bytes and compliance|`scratch/inspect_phase28i_roof_drainage_delivery.py` ->`scratch/phase28i-roof-drainage-delivery-cold.json/log`,exit0|Actual2pageA7 at1:100,2gutters/2flows/2outlets,DIA90/110mm exact;PDF-A2b1.30.4exit0/CAD truthPASS/owned projects0|
|Compatibility/no invented source|Same cold audit compares pre-fix PDF against current source with no layout|ALL2page text/vector paths/page bounds exact;no whole-PDF-byte claim;immutable source ZIP unchanged|
|Original required failures|`scratch/phase28i-roof-drainage-delivery-batchb.xml/log`:2FAIL16.20s;fresh25row matrix exit1|Same4elevations+roof plan below full contract. Local truthPASS does NOT override qualityFAIL|
|Static/source freeze|Ruff9filesPASS;backend Mypy254PASS;1317source/dependency files unchanged through final cold/negative/matrix audit|All jobs terminal;final ink freeze ENDED before checkpoint edits;no commit/push/deploy/native/Cloud|

Current actual PDF SHA256
`3630e425a91efc2ef64de3a61c0783e58868c42979e2e5f4834c905226c9f3ff`;
same-run CAD ZIP
`4bddd9634db4ea7bcd8c6ed201ee02e66ec8c5b1492700ce5c103cdb3d548795`.
Both actual PDF pages rendered and visually inspected after final cold read.
They are controlled-input API outputs,NOT an automatically designed drainage
system,pure UI input,native AutoCAD,Cloud or default-house gallery evidence.
No new native/gallery images replaced existing review material.

Error honesty:initial PDF reader did not recognize MuPDF's rectangle primitive;
corrected its independent outline readback BEFORE the genuine3RED5.88s run.
New negative test initially omitted required project_name,then used a removed
pypdf reader-page API;fixed the test invocation and attached the page to its
writer before editing real operations. No product assertion weakened. First
post-repair API reached BOTH delivered-file checks then failed only serializing
a UUID in the new readback report:147.04s FAIL retained at
`scratch/phase28i-roof-drainage-delivery-api-report-error.xml/log`;not counted
as PASS. Canonical string ID/reporting correction plus stricter metadata checks
then reran the ENTIRE real API case to1PASS132.72s above.

Initial freeze e678cb05...1317files verified unchanged then ENDED. Reporting
freeze888e270d...also verified/ENDED before the stronger visibility negative.
Final `scratch/phase28i-roof-drainage-delivery-ink-freeze.json`,SHA256
`a7fb888be0a46d4e84734a47b83985668d06fa42430b8af69308407d83ff8e4b`,
verified unchanged through all final checks then ENDED before docs. Independent
manifest comparison proves runtime/dependencies/HEAD identical across447/API/
115stages;only3new helper/test reporting/oracle files changed. Do not describe
this as a new full registered result or silently combine unlike test sources.

Still OPEN:BB01 complete floor/storey/fascia/opening sources,full BB02 typed
structural/hydraulic design source and required consumers,BB03 missing-input
honesty,Ref80per sheet/instance,current full lanes,native/exact-SHA CI/deploy/
Cloud/browser/live. Neither original BatchB full-positive assertion changed.

Previous C2 turn is verified progress,not completion. Original BatchB2FAIL
remain;inspection confirms absent floor/fascia/opening/structural/hydraulic
sources,not a renderer-only counter problem. Do not weaken these assertions.

Root confirmed before production(now repaired for shared PLAN delivery):
GeometryData.RoofPlane and BOTH
geometry_loader._parse_roof_planes/load_geometry_from_db dropped the explicit
`properties.drainage_layout` contract and source roof ID. The existing frozen
RoofPlanGenerator._draw_frozen_roof_sheet also ignored all drainage geometry.
CAD uses the actual layout through its shared validator,so the same accepted
source can disappear from A7 PDF. validate_roof_drainage_layout also ignores
contradictory nonempty legacy downspout positions. Export currently retains
the raw properties;do not invent a transport bug in exports itself.

BB02B acceptance before implementation:
- Preserve exact explicit layout/source identity through snapshot JSON and DB
  PDF adapters with independent deep copies;missing layout must not derive it.
- Same shared CAD source validator must reject invalid hashes/IDs/coordinates
  and any nonempty legacy outlet inventory conflicting with explicit layout.
  Absent/empty legacy defaults are not evidence of a competing design.
- A7 PDF must draw ALL supplied gutter/flow paths and physical outlet diameters
  at actual declared scale,from the same mm source as CAD. Read actual saved
  vector paths,circle bounds,physical scale,text and clipping independently.
  Retain hydraulic/structural/source gaps and source identities;no sizing or
  rainfall/member/engineer approval is synthesized. No business redesign.
- Genuine RED before production,actual owned Brief/DB/run/API Generate/Download
  PDF+CAD parity,negative saved-file controls,current affected/static tests,
  source freeze and owned cleanup. UNIT layouts are declared inputs,not an
  automatic program design or native/Cloud approval. Full BB02 remains OPEN.

### C2 Source Decision And Whole-Unit Followup - 2026-11-16

CURRENT C2 SCOPED LOCAL EXECUTION:implemented the approved NEW-run policy,
not a historical migration. Goal remains ACTIVE;release verdict remains FAIL.

| Acceptance / Root Owner | Evidence | Result / Boundary |
|---|---|---|
|NEW pending policy activation:design_runs.create_design_run/execute_design_run|`wall_datum_policy` marker on new runs only;private architecture capture before calculation|No editable ORM wall update;no missing-policy legacy read derivation|
|Shared pure source proposal:calculators.wall_datum_source.propose_wall_datum|Actual next FFL minus slab thickness;complete wall-strip coverage by validated net slab;protect room/part/status/run-bound/structural source|Rebuild dependent floor source profiles;preserve XY/openings/stair voids/setbacks|
|Frozen reader:read_wall_datum_basis + architecture_snapshot loader|Reconstruct prior source and independently rederive full basis/profile hashes;reject malformed/source/quantity/disclosure drift|No hash patching or generated fallback source|
|Disclosure/calculation:orchestrator._calc_architecture + design_runs|Same basis in architecture calculation,immutable snapshot,run warnings and assumptions|Gross source-segment one-side areas,NOT deduplicated masonry/BOQ/structural approval|
|Real Brief/DB API RED before proposal|`scratch/phase28i-wall-datum-api-red.xml/log`:1FAIL18.32s,6actual source walls2.800m versus actual underside2.850m|Engineering/source RED,not connection/setup failure|
|Loader RED before cold-load validation|`scratch/phase28i-wall-datum-loader-red.xml/log`:1FAIL1.34s;modified area delta accepted without raising|Repaired loader source validation,not expected numbers|
|Reader shape and CI coverage RED|`scratch/phase28i-wall-datum-reader-ci-red.xml/log`:4FAIL/1PASS4.05s|Three malformed basis exceptions and missing entire CAD module;object mutation already rejected|
|Whole affected10modules including22new source controls|`scratch/phase28i-wall-datum-current.xml/log`:280PASS285.39s,0FAIL/ERROR/SKIP|Floor/profile/section/facade/stair/protected/legacy snapshots/roof host/CI controls;not full registered regression|
|Whole real new-run API file|`scratch/phase28i-wall-datum-current-api.xml/log`:2PASS158.22s|Both actual cases6changed/18preserved lower walls;mutable DB retains original heights;existing slab/foundation/BOQ tests still pass|
|Independent cold read of saved bytes|`scratch/inspect_phase28i_wall_datum.py` ->`scratch/phase28i-wall-datum-current-cold.json/log`,exit0|6DXFsAC1024/mm0audit/fix;all44wall XY/thickness/heights exact;source length/height/area delta recomputed;owned projects0|
|Current original BatchB2cases|`scratch/phase28i-wall-datum-batchb.xml/log`:2FAIL18.63s|ELEV-SOUTH/NORTH/WEST/EAST,ROOF-PLAN below local contract;NOT waived or relabeled|
|Static/freeze|Ruff9files exit0;backend Mypy254files exit0;owned diff-check exit0|1314source/dependency files unchanged through final cold audit;freeze ENDED before checkpoint edits|

Actual downloaded package SHA256:
`393b71990f084ab5046fad2817bc4dfc3969c94c883c80a3973a0bde6e13f8d1`.
Both actual source captures have delta0.930000m2. This is the sum of one-side
source segment areas and may include shared/duplicate source walls;it is NOT a
new masonry quantity/material price or engineering approval. Existing quantity
calculators rerun against the same new snapshot. Export ceiling constraints
continue through the existing spec ceiling binder/validator;do not claim an
unserialized room ceiling field is the only ceiling authority.

New level-variation tests initially supplied inconsistent old stair surfaces,
correctly rejected before the wall policy. Test inputs now use the REAL stair
solver/profile to rebuild coherent declared variations,not altered validators.
First DTO test failure was a new test's UUID-vs-string dictionary key;corrected
the key,not product IDs. Cold helper first failed only at its incorrect Project
module import AFTER file checks;fixed to real bim_core model and reran all
cold checks,not suppressed. These are not additional engineering RED claims.

Freeze `scratch/phase28i-wall-datum-current-freeze.json` SHA256
`e723ef58677ff8d6e99962d73be461b07b3e4a6ffa548b45d38612bb6a58f395`.
All executions/audits terminal,final verify exit0,then ENDED before docs.
No new commit/push/deploy/native/gallery evidence. PRE-C2 complete unit2400
PASS below is baseline only;post-C2 full registered lanes,BB01/fullBB02-BB03/
source/Ref80/native/exact-SHA CI/deploy/Cloud/browser/live remain OPEN.

USER APPROVED:new unlocked preliminary walls may end at the actual upper slab
underside,with disclosure and recalculated quantities;old/locked geometry must
not change. No beam/structural approval is inferred. The planned dispatcher
stop did NOT occur:ownership probe found the original wrapper absent,no process
was stopped. Real inspection found all8groups already terminal. Independent
audit `scratch/phase28i-roof-source-full-unit-execution-audit.json` exit0 proves
2400executed/PASS,7200unique complete phases,0FAIL/ERROR/SKIP/XFAIL,identical
source afa228ed1c58a0b3c9b78e306d9c6eeb625b84b338d06af38ae5e7c350f007c5
and dependencies. Freeze b6dcb2e19fe82b6c300cd1e22effc8f488c28f7256920e288c8ac2799508b164,
1312files verified unchanged and ENDED before C2tests/implementation. This is
the complete baseline BEFORE C2,not evidence for future changed production.

C2 implementation contract before production:
- Gate only NEW runs via a versioned pending-run policy marker,like existing
  floor/foundation policies. Historical capture/export readers do not derive.
- Transform a private new architecture snapshot,not editable ORM rows or old
  run JSON. Only AI/preliminary rooms with no protected room/wall/boundary/
  opening part are eligible. Actual next-floor net slab region must cover the
  complete source wall strip;stair voids/setbacks are not implicit ceilings.
- Target height is next actual FFL minus its slab thickness minus current FFL;
  reject invalid/nonpositive or opening/explicit-ceiling conflicts. Never
  change floor levels,XY,doors,columns,roof/locked geometry or render tolerance.
- Rebuild derived floor profiles against the changed wall source,then pass
  the same snapshot to calculators and exporters. Record per-wall old/new
  height,length and gross side-area delta plus provenance/review disclosure.
  Gross source-segment area is NOT deduplicated masonry volume or a new price.
  Reexecute existing quantities;do not invent a wall material/catalog/BOQ row.
- Actual source API RED first;positive/negative/protected/legacy/replay source
  tests,real same-run CAD+calculation/readback and ownership cleanup required.
  New output must carry the disclosure in run assumptions and warnings.

Root owners:`architecture_snapshot.build_architecture_geometry_snapshot`
(new capture only),new pure wall/slab source policy,
`design_runs.create_design_run`/`execute_design_run` (activation/calculation/
disclosure). Keep `_upsert_rectangular_room_geometry` and historical fixtures
unchanged;it remains the editable sketch baseline,not a silent old-run repair.

The preceding goal turn made verified progress:BB02A/RH01 source/reader/FK
repairs and322affected/3realAPI execution,not full acceptance. Current direct
readback confirms C2 is still a real50mm source gap:FFL3000 minus slab150
gives underside2850;the generated lower wall is2800. The existing elevation
projection correctly reports it. `_upsert_rectangular_room_geometry` hardcodes
the preliminary2.80m wall;`elevation_storey_projection` is not the root cause.
Do not fill a renderer band or widen tolerance. A source-level new-unlocked-run
height policy needs explicit disclosure and quantity recalculation;old/locked
geometry remains untouched. One asynchronous user decision requested;no wall,
column,slab,engineering value or policy changed while waiting.

Next independent full gate:execute the CURRENT complete registered unit suite,
all8CI partitions,maximum2local workers on the8logical-CPU/16GB host with only
about4.3GiBfree RAM. Use the installed CI Python3.12.15 and unchanged dependencies,
no selectors/suppression/core mocks added. Freeze runtime/tests/AGENTS/CI/HEAD
until every actual process/receipt and independent inventory/JUnit/phase/source
audit is terminal. Do not reuse older2351receipts with this source or label a
collection as execution. This is not a replacement for source/Ref80/full CAD/
semantic/API/native/exact-SHA CI/Cloud gates. Record actual terminal evidence
before promoting any status;no deploy or Goal completion is implied.

### Latest Roof Source Closure BB02A/RH01 - 2026-11-16

Task identity:original Phase28I source/CAD closure,canonical worktree,Artesia
self-review only. Goal ACTIVE;no new commit,push,Actions upload or deployment.
Authority:AGENTS/active28Iplan/Goal attachment,Second Brain/skill routing,
CAD Quality/DXF composition and live/review-packet contracts. CodeGraph was
checked/synced on the canonical target;keyword context ranked unrelated/scratch
symbols,so exact current files/functions were verified directly. Local BM25
`ctx_5efeaed13c_0038`, `ctx_ef66def2d0_0041`, `ctx_0b74c381f7_0040` located the
engine dependencies;their old line numbers are navigation,not runtime proof.

|Requirement|Code and actual verification|Status / remaining gap|
|---|---|---|
|BB02A-R1/R2 explicit source validation|Optional `roof_drainage_model` uses the existing roof properties JSON,requires mm/roof ID/frozen hash/provenance/complete face inventory;checks eaves,outlet hosts,diameters,finite paths and no uphill segments. Original contributor3RED7.40s;22source negatives RED before implementation plus corrected handoff1RED6.23s|LOCAL_ONLY;no schema migration or generated engineering inputs|
|BB02A-R3 actual delivery readback|Existing contributor draws exact source paths/circle radii;drawing-set source map names every child. Source-map/real saved-DXF mutation reader7RED7.98s before repair. Expanded controls reject removed/shifted/duplicate/hidden/wrong hash/diameter/path/bulge/elevation/extrusion/target/width ink|LOCAL_ONLY;declared layout controls are UNIT,not real API source or native proof|
|RH01 report R16-A301-1|Existing snapshot hydration had actual roof floor UUID/null;exports mapper omitted the field. Original recorded-input2RED before one-field preservation;foreign-FK1RED and corrected null-hash1RED4.05s before validation/hash normalization. Actual existing/nullable FK retained,never selected by nearest floor/height|LOCAL_ONLY;ownership metadata only,not bearing or connection design|
|No-source/engineering invariants|All31existing no-layout modelspace entities compare complete raw tag sequences plus exact view contract. Existing roof/calculation/source gaps and values retained;actual source fixture bytes unchanged|PASS for this scoped compatibility check,not complete file-byte/native parity|
|Whole affected modules|322PASS128.34s,0FAIL/ERROR/SKIP in `scratch/phase28i-roof-source-ci-final.{xml,log}`;includes entire source/model/roof/column/CI modules|LOCAL_ONLY,not full current unit/CAD/semantic/API execution|
|Real API and saved bytes|Original nullable/actual-existing-floor API2cases plus original full two-floor CAD API case:3PASS153.47s in `scratch/phase28i-roof-source-current-api.{xml,log}`. Cold saved ZIP6DXFs AC1024/mm,0parser audit errors/fixes;canonical model equals captured source and roof FK equals frozen snapshot;6roof projections/18visible retained gap notes;all3owned projects absent|LOCAL_ONLY;host API uses explicitly owned DB input variation,not UI authoring/Cloud/native|
|CI coverage|Existing guard exposed missing host module:319PASS1FAIL127.20s. Explicit module/API selector2RED1.51s before registering entire9case module and original2API cases in existing lanes|Wiring PASS;actual hosted execution remains NEEDS_EVIDENCE|
|Unchanged full Goal gates|Original2BatchB full-positive assertions rerun unchanged:2FAIL16.92s. Fresh25row quality audit exit1:13LOCAL_ONLY/6NEEDS_DATA/5NEEDS_TEST_PROMOTION/1separate gate;truth PASS does not override quality FAIL|FAIL_RELEASE_NOT_READY;BB01/full BB02-BB03/source/Ref80/full/native/exact-SHA CI/Cloud/live OPEN|

Owned product files:generators/roof_drainage_model.py(new typed source reader),
dxf_architectural_views.py(existing solved contributor),drawing_set_model.py
(source validation/map/null hash),drawing_sheet_scorecard.py(independent saved
geometry inventory),services/exports.py(actual nullable FK transport).
Owned tests:unit/test_phase28i_roof_source_eligibility.py and
services/test_phase28i_report_roof_host.py. Existing scratch/ci/cad_shards.py and
test_cad_shards.py enforce full module/API selection. Paths relative to backend
app/tests respectively;no vendor,immutable fixture,calculator formula or route
budget was edited. Ruff9files PASS;backend Mypy253source files PASS.

All execution/cold/static audits terminal;1312file/dependency freeze
`scratch/phase28i-roof-source-ci-final-freeze.json`,SHA256
7bdef11855534cbdea0bd74ecedb5c7e82b920e557bc517f279a1c403d97c283,
verified unchanged after all receipts and again after final no-source replay,
then ENDED before AGENTS/plan/knowledge/vault checkpoint edits. Earlier
2cdc0898.../298c1f39...freezes also verified/ended before their followups.

Known risks and unverified work:
- PLAN contract v1 has one flow path per source face and eave-reference gutter
  traces,not split catchments,3D gutter levels,channel sections,freeboard,
  outfall capacity or structural approval. Keep the original NEEDS_DATA notes.
- No producer guesses a drainage layout. The positive layout is explicitly
  declared UNIT input on retained geometry,not an actual API-generated design;
  do not replace vault/native snapshots with those UNIT images.
- Full BB02 still needs real structural/hydraulic source,shared PDF/legacy
  drainage-source reconciliation and consumer validation before release. This
  additive CAD consumer does not establish cross-document feature completeness.
- Cold log retains missing-default-ARIALUNI font warnings. Delivered6DXF
  Sarabun profile/font/style/glyph bytes passed the actual font reader;this is
  not a fresh native typography/readability approval.
- Two new visibility tests initially demanded a drainage-only error although
  hiding A-ROOF correctly rejects the entire roof boundary;exact expected
  boundary-error classification corrected,not weakened product visibility.
- Initial new handoff test omitted the existing wall_ids argument;initial
  hash test passed raw UUID dataclasses instead of the canonical payload.
  Those invocation/serialization failures are not engineering RED. The
  corrected assertions were rerun RED before their corresponding changes.
- First BatchB invocation omitted its test class and executed0tests/exit4;
  only the subsequent actual2FAIL16.92s is execution evidence. Cold view-count
  metric initially counted3dictionary keys;corrected from actual6`views` rows,
  with unchanged verdict and the real per-view results retained in cold JSON.

Current evidence: `scratch/phase28i-roof-source-current-api-cold.json`,
`scratch/phase28i-roof-drainage-no-source-current.json`,
`scratch/phase28i-roof-source-batchb-executed.{xml,log}`,
`scratch/cad-quality-current-state/index.json` and root release scope-audit.
Old results below retain their own dated sources/scopes,not current full green.

### Earlier FR06/FR07 Scoped Closure - 2026-11-16

Complete registered unit baseline remains2351executed/2349PASS2FAIL/7053actual
phases,0ERROR/SKIP/XFAIL. Its audit and immutable interrupted/terminal receipts
were NOT edited to green. The two additional historical omissions are now
source-quantified instead of silently accepting arbitrary failures. New helper
behavior RED1FAIL21.30s preceded the test-helper repair;two exact geometry/
restoration controls plus that assertion3PASS77.52s. Both historical ZIPs stay
unchanged and FAIL,with all previous failure-set equality checks retained.

The actual-source restoration controls copy only the proven omitted parent
wall primitive to its detail layer in explicitly named non-delivery ZIPs.
Missing geometry then disappears;the helper returns no context obligation,
while other historical defects keep the package FAIL. Model/calculation/
standards source proof bytes stay exact. This proves the diagnosis is physical
geometry,not merely echoing the production failed-check label. No core model,
engineering value,scale,source archive or production renderer changed in FR07.

Hosted deadline contract RED2FAIL2.57s preceded only job timeouts10/15->30min.
Actual broader run162PASS2FAIL found missing CAD selector registration;retain
that RED too. Whole existing sanitary_spatial_basis module then added to CAD,
not removed from any lane and no guard weakened. Final entire affected
four unit modules plus the complete CI protocol module:178PASS347.64s,
0FAIL/ERROR/SKIP at
`scratch/phase28i-historical-context-ci-registered.{xml,log}`. The new timeout
and all8groups/fail-fast:false/max-parallel8assertions pass;actual hosted
30minute execution is still UNPROVEN. Actionlint1.7.12exit0,Ruff PASS,
backend Mypy252PASS. No engineering search-state/time budgets changed.

Actual fresh Brief/Run/PostgreSQL/Generate/Download one-floor original API
case1PASS153.27s at `scratch/phase28i-historical-context-current-api.xml`.
Separate-process saved-byte readback:
`scratch/phase28i-historical-context-current-api-cold.json` PASS;package
125aea58a6d2beb1e71608b06b3263551cd1a9bade66eef5f0a615d009cf5ff4,
all5DXFs AC1024/mm/AUDIT0errors0fixes;both actual wet final frames/source
coordinates agree and the independent raw LINE context detector finds no
missing geometry. Source/spec/run/export lineage verified;owned project count0
in the explicit isolated local test DB. Package bytes unchanged by readback.
This is not native,Cloud,human approval or all source/Ref80 closure. The API
ran before the final selector-only addition;current cold readback/runtime are
identical,not a falsely relabelled new API execution.

Final1311file/dependency freeze349c7eb07a50c822f51cb2dcf5130c8430bdf2b99088d48471f45013510086e7
verified unchanged through affected tests/cold/static/collection;all owned
executions terminal,freeze ENDED before checkpoint edits. Current unit
inventory2354is COLLECTED ONLY,0execution events in its collection receipt:
`scratch/phase28i-post-fr07-unit-collection.json`. Do not assert all2354passed
or sum overlapping scoped counts. Full current CAD/semantic/unit/API,BB01-03,
all-instance source/Ref80/native/exact-SHA CI/deploy/Cloud/browser/live remain
OPEN. No new commit,push,Actions upload or deploy. Goal ACTIVE,release NOT READY.

### FR06 Current Registered Unit Execution And Hosted Deadline RCA - 2026-11-16

TERMINAL audited2026-11-16T16:24+07:WHOLE registered unit2351executed,
2349PASS2FAIL,0ERROR/SKIP/XFAIL,7053actual setup/call/teardown events. Independent
exact/disjoint inventory,JUnits,source/dependency/HEAD audit exit1 faithfully
retains both failures:`scratch/phase28i-current-unit-execution-audit.json`.
Whole missing5/7/8recovered;no partial dots reused as execution. Original1311
file/dependency freeze verified unchanged after all owned processes ended;
freeze now ENDED for dependency-wise RCA/RED work below. Whole unit is FAIL,
not release proof. Hosted semantic job131954123969also independently confirms
`The job has exceeded the maximum execution time of 15m0s` and missing terminal
receipts. Actual hosted runners:unit1`GitHub Actions 1000012994`,semantic8
`GitHub Actions 1000013005`,both ubuntu-24.04. No queue/concurrency speculation
or new hosted run. Consult the related CI feedback-ladder skill;current workflow
facts and actual annotations override its older self-hosted routing examples.

Recovery2026-11-16T15:58+07:original tool session16496terminated1073807364;
session37467is missing and actual owned shard processes are absent. Windows
System6006stop10:39:05.994+07 and6005start15:54:46.672+07;OS boot15:54:35.
This independently establishes another host shutdown,not an assertion failure
or a reason to reinterpret incomplete logs as passing tests. Five terminal
receipts survive:unit1=287PASS793.50s,2=287PASS557.78s,3=292PASS498.43s,
4=293PASS490.39s,6=298PASS425.29s. They record identical collected inventory,
source_before/after2687ba1113...and dependencies1e91a120.... Unit5/8have only
partial logs,no terminal receipt/JUnit;unit7never started. Overall INCOMPLETE.

After reboot,the original1311file/dependency freeze verified unchanged exit0;
Python3.12.15 and source_state2687ba1113069c355716bf0dad3d2ac70ac8444a3778db521aad4e02a3b701db
were reverified. Restart ONLY whole missing groups5,7,8at
`scratch/phase28i-current-unit-recovery/`,max2workers;preserve interrupted
logs and all terminal receipts byte-for-byte. The existing independent
whole-suite auditor supports `--supplemental-directory`;it must prove exact
disjoint union,all2351nodes/actual setup-call-teardown events,matching JUnit,
source/dependency/HEAD and no skip/xfail before any full-unit PASS claim.
Unit fixtures do not use DB,so this recovery does not silently restore or
change Neon/Cloud or depend on the stopped local test PostgreSQL.

Previous Goal turn PROGRESS:FR05 production reader repaired after actual RED,
6/809scoped checks and cold exact-source/parity proof completed. This turn
starts the WHOLE registered unit inventory on the repaired runtime,not a
selected green subset and not reuse of pre-repair unit1/semantic8 receipts.
Output:`scratch/phase28i-current-unit-full/unit-{1..8}.{json,xml,log}`.
Python3.12.15;explicit isolated local DB environment though unit/conftest
disables DB fixtures;real pinned validator. Two serial queues(odd/even),at
most2active test groups;no parallel DB lifecycle. All eight groups are required
regardless of earlier failures. RUNNING is not PASS. Do not edit runtime,
tests,CI,AGENTS,dependencies or HEAD during this freeze.

Current source_state2687ba1113069c355716bf0dad3d2ac70ac8444a3778db521aad4e02a3b701db;
1311file/dependency freeze
`scratch/phase28i-current-unit-full-freeze.json`,SHA
8b368d29842e6b8fe079a3f3edfa3cb0091f1caf51ec80d919887a899a9eb1e9.
After terminal executions,run the existing independent full inventory/JUnit/
setup-call-teardown/source/dependency audit,not just sum progress dots. No
whole unit/native/CI/Cloud acceptance is established by starting these queues.

Read-only hosted verification found a separate confirmed capacity defect:
actual CI Required run43445537773,HEADedde6a4846c8b2add58fc17ab852a0bdc9b183ea,
job131954123787(`test-backend (1)`) has GitHub check annotation:
`The job has exceeded the maximum execution time of 10m0s`.
Job setup began2026-11-13T14:45:16Z;pytest14:46:31Z;cancelled14:55:27Z.
Receipt upload then failed because unit-1.json/xml did not exist. Commands:
`gh api repos/Pruek-Sang/scaffold/check-runs/131954123787/annotations` and
`gh run view 43445537773 --json jobs`. This is an ACTUAL historical hosted
timeout,not a guess from local speed and not proof about current dirty code.
Current workflow `test-backend.timeout-minutes` remains10;semantic remains15.
Canary43445537797success at the same OLD HEAD is not the new dirty source or
whole CI/deployed live acceptance. No workflow was triggered by this inspection.

Required followup after this frozen diagnostic ends:use measured terminal
shard times and existing setup/coverage costs to provide adequate bounded job
execution time(and refresh truthful duration balancing where needed),with a
configuration regression before editing CI. Do not enlarge engineering route
budgets,skip slow tests,swallow receipt errors or downgrade cancelled jobs to
PASS. Retain the whole-inventory gate. Actual exact-SHA CI must subsequently
execute to completion;wiring/static checks do not close this hosted defect.

Budget contract after terminal audit:both actual Python unit/semantic jobs
receive a bounded30minute job ceiling. Measured unit maximum901.13s and
semantic8actual1045.38s already exceed(or nearly consume)the old entire job
allocation before checkout/containers/dependencies/coverage/artifact handling.
30minutes provides bounded setup/instrumentation headroom;it is not a promise
about hosted completion. Keep8groups,max-parallel8,fail-fast:false,whole-inventory
receipt audit and fail-closed artifact handling. Add actual-YAML configuration
REDs before changing either timeout. Do NOT change any CAD search-state,
per-sheet routing time,geometry,text size,scale or acceptance threshold.

Actual deadline RED2FAIL2.57s before the YAML-only10/15->30minute repair:
`scratch/phase28i-hosted-deadline-red.{xml,log}`. No routing budget change.
Actionlint1.7.12actual changed workflow exit0. Subsequent whole affected
164case run is162PASS2FAIL377.00s,0ERROR/SKIP;retain it at
`scratch/phase28i-historical-context-ci-final.{xml,log}`. Both new failures are
existing direct-core CI inventory guards:sanitary_route_model and
cross_artifact_trace require the already existing
`src/backend/tests/unit/test_phase28i_sanitary_spatial_basis.py` in CAD/API.
It is collected in the whole unit suite but absent from the explicit CAD
selector list. Fix `scratch/ci/cad_shards.py::SUITES['cad']`,not the guards or
engineering model. Source/dependencies1311verified unchanged through this
run and actual fresh one-floor API1PASS153.27s;all jobs terminal,freeze
ac904455...now ENDED before the selector-only repair. No new hosted execution
or deployment. Full affected rerun and strict execution inventory remain.

### FR07 Historical Final-Frame Expectations RCA - 2026-11-16

Actual complete unit REDs retained:
`test_phase28i_floor_plate_facade_datum::test_actual_download_preserves_facade_truth_and_rejects_undisclosed_installation_gaps[one-floor]`
and `test_phase28i_rcp_full_floor_truth::test_historical_full_floor_package_retains_rcp_but_exposes_missing_facades`.
Both reject one newly detected P-702 detail_wcs_coordinate_parity failure
outside their formerly exact expected historical-failure sets. Do NOT weaken
the production reader or simply add an unexplained failure to those sets.

Independent RAW LINE/identity readback(no production signature/comparison
helper) intersects parent P-201 wall geometry with the ACTUAL final crop AND
inverse-transformed paper viewport. Subtract the P-702 same-wall/same-room
geometry with only1e-6mm numerical buffer;then separately measure the omission
inside the strip newly exposed beyond the provisional source crop. It proves:

| Pinned actual archive | Actual missing wall/room | Geometry inside final/new strip | Actual physical view |
|---|---|---|---|
| one-floor bfcf4b1ee1bc7731e3bef625d916b7c074de210afa5740f0f491562d4bfec350 | wall fbc445da-e4a2-498d-a7c3-1b56f9f67574 / room 44a99766-ee05-4b5e-aff0-dc89cdc1d428 | x3800..3950,y6875mm;150mm missing | 1:25,90degree;finalY2888.929..7088.929 versus provisional2475..6675 |
| canonical RCP fe8d8e170f6f116abeacb9006b2a03f9a808671477cc1454f9909f4998c9c8af | wall29e25311-438d-45f4-84ac-3db1c9040b3a / room6c2715a0-8393-4780-93cd-ee7852da18a2 | x1872..3872,y6900mm;2000mm missing | 1:25,0degree;finalY6618.75..10318.75 versus provisional6975..10675 |

Thus FR05 exposed real additional HISTORICAL omissions;these are not missing
walls in the current generated font-source package,whose source-linked final
frames and full truth passed. Original historical ZIPs and their hashes must
remain unchanged and still FAIL. Raw diagnostic:
`scratch/phase28i-historical-final-frame-diagnostic.log`. Its initial inline
tests-namespace import error was tooling setup,not an engineering/test RED.

Required acceptance BEFORE correcting those historical expectations:
R1 independently assert exact source-owned missing LINE length/coordinates in
both archived final viewports,not just the new failed-check label or count.
R2 an actual-source wall-restoration control must make that missing-geometry
diagnosis reject;do not accept a failure merely because the truth report says
FAIL. Use real source primitives,not dummy engineering data.
R3 retain every earlier facade/foundation/installation/opening error and exact
failure-set equality. Add only the independently proven context obligation;
unknown extra failures must still reject. Never replace an archive or call it
PASS. Existing/current-generated final-frame/source-wall deletion controls
must remain passing. Add a real fresh one-floor API check where feasible.
R4 production geometry/values/scale stay unchanged. Self-review,test all
affected modules and keep the whole2351RED result distinct from subsequent
scoped reruns. Full current/BB01-03/native/CI/Cloud/Ref80 remain required.

### Latest FR05 Scoped Closure - 2026-11-16

Original registered unit1 actual RED286PASS1FAIL retained. Stronger end-to-end
assertion then failed BEFORE production repair:1FAIL122.19s,0ERROR/SKIP at
`scratch/phase28i-wet-frame-handoff-red.{xml,log}`,
`TOP_LEVEL_GATE_IGNORES_ACTUAL_WET_FRAME`. This includes P-701's previously
passing but unaudited final-frame path,not just the P-702 counter.

Root repair is only `cad_truth_gate._verify_plan_coordinate_parity`:derive the
actual final crop from the active viewport's XDATA when present,check canonical
wet-room mode/source kind/source ID,then retain finite ordered-coordinate and
existing source-crop/physical-coverage checks. Immutable source contracts lack
that fitted frame. Do not change any geometry,dimension,scale,profile or fixture.

Whole existing font-adoption module6PASS226.74s,including the real fresh process
with empty host font cache,all original missing-font/profile/hash mutations,
and new actual source-wall deletion/invalid-frame negatives through the TOP-LEVEL
ZIP gate. Surrounding whole truth contract+seven wet modules+both actual-source
semantic frame tests809PASS285.37s. Both have0FAIL/ERROR/SKIP. Receipts:
`scratch/phase28i-wet-frame-handoff-{final,regression}.{xml,log}`.
No assertion,existing negative,core logic,export value or mock was weakened.

Cold SAME original RED ZIP now passes without changing its bytes. Actual
P-701/P-702/P-703source-wall comparisons44/44,43/43,54/54:the final frame both
excludes obsolete context AND includes newly exposed source ink. Report:
`scratch/phase28i-wet-frame-handoff-cold.json`. Independent BEFORE/AFTER real
generations contain exact6DXF bytes and15unchanged source proof files,including
model/calculation/standards. Two derived gate reports legitimately change after
the reader fix;cross-artifact report differs ONLY in execution timestamp.
`scratch/phase28i-wet-frame-handoff-byte-parity.json` retains every member hash.
The initial all-proof equality assumption failed and was corrected explicitly;
it is not engineering RED or permission to normalize source proofs. New package
acceptance remains NEEDS_EVIDENCE with drafting/native/human blocking gates,
NOT release PASS or a revocation of the user's human-edit deferral.

1311file/dependency/HEAD freeze3b01639b5abd447f8ba8c9427be69729d348fb12d53158c4ac099e52a873db40
verified unchanged through both runs,cold readback/parity/static audits;all
owned jobs terminal and freeze ENDED before checkpoint edits. Ruff PASS;
backend Mypy252PASS. No commit/push/deploy/native/gallery replacement. Earlier
semantic8only221PASS and unit1partial are pre-repair diagnostics,not current
full acceptance. Unit2interrupted/unit3-8unexecuted remain explicit. Required:
current full CAD/semantic/unit/API execution,BB01-03source,Ref80/native and
exact-SHA CI/Cloud/browser/live. Goal ACTIVE,FAIL_RELEASE_NOT_READY.

### RR03H Standalone Complete Migration Contract - 2026-11-16

The original whole93 RED at standalone floor is retained. Full raw diagnostic
pins2145old/2176current records,37additions(36source gap TEXTs+one SLD STYLE),
6removals(the E-SLD metric scale bar only),0ambiguous regions. Compare ALL2139
remaining old records with a bijective handle map. Source notes must match the
actual roof/view/gap inventory and readable/separate physical rows. New STYLE
must equal old Standard in every field except its new handle/name. STYLE table
count increases exactly1. Never accept extra fonts/geometry/hidden entities.

SLD model entities alone may gain the approved paper profile and ONE rigid
horizontal translation. Validate topology/captions/ports/physical size/source
hash first,then independently project old glyphs,captions and connections using
the registry recipe,not the production formatter. Prove raw->loaded->tags is
exact for each old source entity BEFORE using an ezdxf copy for its explicit
bounded transform;restore handle/owner on that copy. All other raw tags stay
exact. NTS viewport center must match measured full source ink AND the computed
other-view boundary+half viewport+5paper mm. Require the actual3mm summary gap.

Only E-SLD paper may migrate A3->A2/NTS/no-metric-bar;only the six roof-note
views may recenter vertically at their unchanged1:50 ratios with all ink inside.
All other geometry,dimensions,owners,units/fonts/XDATA/CLASS/header fields stay
exact,apart from already approved expected-side layer colors and GUID order.
HANDSEED increment must equal36notes+1style+18new serialized E-SLD paper
records+1temporary main viewport. Verified library page_setup calls
reset_viewports(which creates a main viewport),then _draw_paper_space deletes
it and creates the delivered main viewport;that explains the one unused handle,
not a blanket high-water waiver. Add actual whole-output corruptions for house/
roof/dimension/notes/style/owner/SLD port/caption/paper/scale/HANDSEED/removal.
Only then can the original replay reach its real second-generation byte check.
Offline same saved-byte prototype now validates all2139remaining records,
2102bijective handles,114SLD model entities,36source notes/1style/6removed bars,
6roof views and18paper records. Early prototype failures were reader setup:
missing canonical-font registration and dxftags has no optional keyword.
Inspecting the library established TagCollector(...optional=False) plus
entity.export_dxf matches the real AC1024 writer;old raw->collector equality
is asserted BEFORE every entity transform. These were harness errors,not
engineering REDs or production changes. Add formal actual-output controls
and run the complete module;offline success is not original replay PASS.

### Latest Scoped Closure - 2026-11-16

RR03H current whole110PASS458.77s,0FAIL/ERROR/SKIP. These are the complete
routing/raw/presentation unit module101cases,whole drawing-convention7cases
and both real titleblock roundtrip cases. The original historical replay NOW
passes all5DXFs and its real second-generation byte comparison;3historical
model/calculation/standards proof bytes remain exact. Prior93FAIL at standalone
floor is superseded,not a current open defect. All16new actual floor mutations
reject:house/roof/dimension/notes/font/owner/port/caption/glyph/printed scale/
paper media/roof viewport/HANDSEED/removal/CLASS. No production/fixture change
for H. Original8CAD failures all have scoped repairs,NOT a current full-suite
claim. Earlier164cases163PASS1FAIL predates color edits and remains historical.

Production closure:standalone A2/NTS fitting runs after raw discipline-source
capture;no fitted glyph/font resources leak into the other discipline outputs.
Actual caption minimum2.5paper mm and summary glyph clearance3mm are checked.
Only the complete NTS schematic bay moves beyond other real source views;
source RCP raw tags/building geometry stay identical,all38symbols/37connections
and9summary fields survive. AdaptiveACI7 E-TEXT/E-PANEL/X-TBLK gives black on
white and white on black with no truecolor override;actual6RED->6PASS.
The circuit layer color and every lineweight remain unchanged.

Cold independent process proves complete14334retained raw records across all
5DXFs(A2541/E6588/P2584/S482/floor2139),all source-note/style additions and
NTS-only removals;550raw ATTRIBs/0reader errors/0fixes. Actual8DXF/proof payloads
match BYTEexact across two saved real generations. Their762producer files,
HEAD/Python/dependencies were verified identical despite different test
harnesses. The original formal test additionally proves two fresh generations
within the current freeze. Whole ZIP-byte identity is NOT claimed. Actual ZIP
paper preview inspected:2572x1818,24592dark pixels,readable black text,NTS,
no foreign floor/RCP ink. Sarabun resource registered before drawing. Preview
is EZDXF only,NOT native AutoCAD,Cloud or Ref80 acceptance.
PNG SHA8835abea721c5ddb3316ccbe4ae9067b767d5ee1c15f721e19b8e69cb6d22a1b.

Source/dependency freeze d0c2f40065ed2fe8c7f9fa4350a4ed05938bed6c99d2924d5413d8aca5653316
1311files verified unchanged through terminal tests/cold/static audits,then
ENDED before AGENTS/plan/checkpoint edits. Full backend Ruff and Mypy252PASS.
Receipts:phase28i-floor-raw-final.{xml,log,freeze.json},
phase28i-full-raw-cold.json,phase28i-standalone-sld-paper-current.png(same DXF
member bytes,not a recaptured native screenshot).
No fixture replacement,source/number/scale waiver,commit,push or deploy.
Source/BatchB/Ref80/full/native/exact-SHA CI/Cloud/browser
gates remain OPEN. Goal ACTIVE and FAIL_RELEASE_NOT_READY. Human CAD edit and
business-document/pricing redesign remain DEFERRED;PDF/A stays in scope.

### RR03E Result And RR03F Root Cause - 2026-11-16

RR03E whole63:62PASS1FAIL307.07s,0ERROR/SKIP. All19 new electrical
controls PASS(complete6588raw records/38symbols/37connections/12circuits/
38labels/114vertices/9summary fields plus18actual corruptions). The original
replay now fails at standalone dxf/floor-1.dxf,NOT A/E. Freeze19d4b638...
1309files verified unchanged after terminal run,then ENDED before edits.
Receipts:phase28i-electrical-raw-current.{xml,log,freeze.json}.

RR03F read-only saved-byte inspection found a real missed presentation path,
not only a stale expected archive. Standalone E-SLD has ratio200 with220model
mm summary/captions=1.1paper mm. Its expanded summary extends down to33097.34
while other SLD content reaches34000model mm. Bounding extents alone do not
prove individual glyph collision,but the physical font violation is definite.
Root:DXFGenerator._draw_auxiliary_views selects A3/scale from initial bounds
and never calls the existing final SLD text/glyph/port/disclosure normalization.
The discipline path does call _normalize_text_for_scale with A2/NTS policy.
Also _draw_paper_space computes display_scale but still writes SCALE ATTRIB
from the internal numeric ratio;the discipline composer repairs that later,
whereas standalone has no such repair. Do not bless these differences as a
historical migration. First add real auxiliary producer REDs for summary,
all captions and NTS/titleblock/no-scale-bar. Reuse the SAME SLD paper policy
and final normalizer in standalone,with actual source-derived bounds and
summary metadata. Building coordinates/calculation/source proofs stay fixed.
Then prove legacy raw migration separately,including every unaffected record,
new required font/style metadata,source notes/ports/physical sizes/viewports.
Full/BatchB/source/Ref80/native/exact-SHA CI/Cloud remain OPEN.

RR03F real producer RED:3FAIL4.19s,0ERROR/SKIP. Summary fails
SLD_SUMMARY_CAD_TINY;UTILITY caption measures220/200=1.1paper mm;
schematic metadata says1:200 instead of an explicit NTS display contract.
Receipt:phase28i-standalone-sld-red.{xml,log}. Before production edits clarify
the backwards-compatible schema:retain drawing_scale as the numeric viewport
transform consumed by cad_quality,add display_scale=NTS for schematic output,
and use that display in titleblock/footer/no-metric-scale-bar. Both fields
must be asserted;do not change the numeric viewport test to accept NTS as a
number. The title consumer must honor display_scale with legacy fallback.

RR03F first shared-profile run:1FAIL2PASS5.13s. Caption minimum and honest
NTS display now pass. The remaining independent measured-ink test found only
310.23model mm clearance at ratio150(2.068paper mm),below3mm. This is a
clearance failure,not proof of overlapping glyphs. Root shared
electrical_sld_presentation.fit_sld_symbols_to_paper uses mtext_size layout
height,which excludes the extra visible glyph descent. Measure the actual
note bbox bottom relative to insertion before placing it above the drawing;
retain the3paper-mm requirement for standalone AND discipline paths.
Receipt:phase28i-standalone-sld-first.{xml,log}. No tolerance relaxation.

RR03F metadata-consumer RED:1FAIL3PASS5.99s. Actual auxiliary gate correctly
checks numeric transform and title separately,but accepting arbitrary
display_scale allows a false1:100 title echoed in metadata to pass. Restrict
the new explicit override to the defined electrical_single_line_diagram/NTS
contract;old entries without an override retain their numeric contract.
Receipt:phase28i-standalone-sld-gate-red.{xml,log}. Reader controls are real
saved producer geometry/text,not mocked topology or skipped package checks.

RR03F first WHOLE163:129PASS34FAIL297.36s,0ERROR/SKIP. Both whole SLD/PDF/
Solar modules and all15 standalone controls pass;33 A/E migration controls
fail at their valid-baseline guards plus the original replay,not33 independent
new engineering defects. A receives an extra STYLE and E handle identities
shift because standalone normalization adds SCAFFOLD-SLD-SANS before the same
legacy_floor_bytes are reused as discipline source. _copy_group imports all
tables and then the discipline pipeline normalizes the already fitted SLD
again. This is a producer-boundary regression;do not loosen raw inventories,
old handle alignment,styles or geometry to accommodate it.
Freeze4313c75c...1310files verified unchanged after terminal tests and saved-
byte audit then ENDED. Receipt:phase28i-standalone-sld-final.{xml,log}.
The saved-byte cold audit separately proves readable standalone/main SLD,
550raw owners/5DXFs0fixes and3historical source proofs exact;it does NOT close
the raw regression above. Split final delivery presentation AFTER capturing
the unformatted in-memory discipline source. Deliver only the finalized floor
bytes;never add a second downloadable raw/illegible copy. Apply that boundary
to ZIP and both direct single/composite DXF paths. Keep all prior raw tests.

RR03F boundary WHOLE163:162PASS1FAIL406.10s,0ERROR/SKIP. All A/E raw
controls restored unchanged;remaining node is original standalone-floor raw
migration. Main SLD/PDF/Solar modules pass. Saved-byte cold audit passes both
SLDs(38symbols/37connections/9fields,2.5paper-mm captions,3mm actual-ink gap),
5DXFs/550raw owners0fixes and3historical source proofs exact. Mypy252 and
full backend Ruff PASS. Sourcecf8389a8...1310files verified unchanged after
terminal tests/audits then ENDED. Receipts:phase28i-standalone-sld-boundary,
phase28i-standalone-sld-cold.json and phase28i-standalone-sld-mypy.log.

RR03F visual followup:actual ZIP E-SLD paper preview shows foreign plan/RCP
ink through its wide viewport. This is NOT AutoCAD/native proof,but real
serialized data confirm E-SLD has no layer isolation and RCP shares E-TEXT/
E-CIRC,so freezing all non-SLD base layers cannot fully solve it. Do not hide
or remove source entities. Final delivery can move the entire NTS schematic
as ONE rigid bay beyond all other modelspace ink,leaving building geometry,
internal ratios,all ports/captions and the captured discipline source intact.
Compute clearance from actual other-ink bounds and physical viewport width;
no project-ID rules. Extend the real auxiliary fixture to include its actual
RCP source and require no visible foreign entity in the full viewport frame.
Keep standalone numeric/source/paper/raw regression and fresh-repeat gates.
Isolation RED executed1FAIL5.07s with actual RCP-F1 A-DIMS entity26A inside
the SLD viewport;phase28i-standalone-sld-isolation-red.{xml,log}. No font or
geometry tolerance change is permitted to silence foreign-view ink.

RR03F isolation whole164:163PASS1FAIL400.40s,0ERROR/SKIP. All16 current
standalone controls(including actual foreign RCP moved into the viewport)
and unchanged A/E migration controls pass;original standalone raw equality
still FAIL. Freeze966e31f9...1310files verified unchanged then ENDED before
the user's requested color fix. No new commit/push/deploy/full acceptance.

RR03G human color request:the white-paper preview's yellow captions are not
acceptable. Root drawing_conventions.CANONICAL_LAYER_SPECS declares E-TEXT
and E-PANEL ACI2(yellow),X-TBLK ACI6(magenta). Preview-only black conversion
does not fix editable CAD. Require adaptive ACI7 for these three layers,
with no overriding truecolor,so real white-paper ink is black and dark-model
ink remains white. Preserve CTB/lineweights and colored circuit distinctions;
no geometry/source/value change. Add real saved auxiliary CAD/RenderContext
checks on both backgrounds before changing production. Historical expected
comparison may migrate ONLY those explicit layer-color fields after RED;
never normalize current colors or waive arbitrary layer/style changes.
RR03G executed6FAIL9.77s before the three production layer-color edits;
then6PASS4.55s after them. Tests resolve actual saved CAD entity colors on
white AND black backgrounds,not a preview-only ColorPolicy override.
Receipts:phase28i-sld-contrast-{red,current}.{xml,log}. Preserve the circuit
layer's color and every lineweight. Add actual raw E-TEXT color corruption
control;all unaffected raw tags/records still compare exactly. This is not
whole regression/native/Cloud proof.

### Raw Replay Followup - 2026-11-16

RR03A implementation contract:the original A-ARCH RED remains the baseline.
Compare every old raw record after expected-only owner correction,full CLASS
sorting and a bijective handle map. New records must be exactly the source's
roof-plane/gap-code/view inventory,visible/readable/separate;HANDSEED may grow
only by their count. Existing view geometry may undergo ONE rigid translation
per matched ground datum,including hatch paths and anonymous dimension blocks;
all other tags stay exact. Independently check actual roof XYZ from source.
Viewport may recenter only at unchanged physical scale and if all owned ink
fits. Source IDs,units,fonts,measurement values,styles,pointer relationships,
block membership,unaffected geometry or old warning strings are NOT waived.
Add actual output vertex/hatch/dimension/owner/source-note/scale mutations;
they must each fail the corresponding independent check. A2SLD/floor remain
separate OPEN requirements until their own complete migration contracts pass.
The first raw BLOCKS difference is retained *D161,not referenced *D193 after
final dimension re-render. Historical initial-render blocks persist in the
file and shift with initial packing. Verify BOTH files have no INSERT or
DIMENSION reference to an eligible anonymous *D block;then permit only ONE
rigid translation for its complete member inventory. Compare every member's
shape/scale/text/style/owner exactly;never waive orphan contents or derive
separate offsets per record. A single vertex/member mutation must still fail.

RR03A first whole44:42PASS2FAIL157.74s,0ERROR/SKIP. Original strict replay
now passes A raw migration and fails at E-ELECTRICAL(NOT a new engine fault).
Actual A positive2541raw records/36source notes/2504bijective handles/3968
coordinates/64unused dimension blocks passes;12of13real mutation cases reach
and pass their rejection checks. The remaining hatch-pattern control selects
a SOLID section-wall hatch,which correctly has no pattern44. Correct only the
mutation selector to a real patterned ELEV/SECTION hatch,not a fallback/skip.
Sourcefreeze f8e43903...1308unchanged after terminal run then ENDED before
test-only selector edit. Keep original E/floor equality FAIL until bounded.

RR03A FINAL SCOPED LOCAL:whole44cases43PASS1FAIL169.37s,0ERROR/SKIP;all14new
Acontrols PASS(one positive+13actual mutations). The only failing node now
reaches E-ELECTRICAL,not A-ARCH. A2541raw records/36source notes/2504bijective
handles/3968coordinates/64unused dimension blocks checked. Mutations cover
wall/roof vertices,hatch path/pattern origin,dimension definition,unused-block
vertex,raw owner,missing/wrong/undersized note,viewport scale,level text and
CLASS flags. No production/immutable fixture change. Ruff3PASS.
Cold independent saved-byte reread confirms complete A migration and P2584/
S482raw equality;all550owners valid,5DXFs0reader errors/0fixes,5DXF+3proof
freshBYTErepeat and3historical source proofs still exact.6roof-source views/
12circuit38symbol37connection9summary readback retained. Freeze
9b52e3f7efc2127c50dfbd9ddd1e64e36cf5b7ef2bba0fe353e5a4f1c0fa9141
1308files/dependencies unchanged through tests/cold/static audit then ENDED.
Receipts:phase28i-architecture-raw-{final.xml,final.log,cold.json,
final-freeze.json}. No full/native/Cloud/Ref80 or original replay PASS claim.

RR03E NEXT RCA:electrical_sld_presentation.fit_sld_symbols_to_paper and active
cad_package_contract A2/NTS paper recipe intentionally differ from old A3.
Raw Echanges are paper LAYOUT/2VIEWPORT/titleblockX,38INSERT glyph transforms,
38wrapped device labels,37connection endpoints and the9source-field summary.
Need independently bounded paper/symbol/label/port/source-note migration;
all E201/E602/unaffected records,ratings/IDs/circuits/fonts/units/owners must
stay exact. Never run production formatter to manufacture expected output.
Standalone floor separately adds36source notes and9SLDsummary fields plus
6view recenterings. Read-only actual source notes are in distinct rows,not
the same initial insertion position;do not invent an overlap RCA from the
initial _draw_roof_source_gaps call before downstream fitting. E/floor/raw
full/BatchB/source/Ref80/full regression/native/exact-SHA CI/Cloud remain OPEN.

RR03E implementation contract:use historical_electrical_raw reader,not the
production presentation adapter. Recompute topology from the actual immutable
source;all device/edge identities,ports and model hashes must match. A2/NTS
internal presentation ratio150 must produce registry-sized physical symbols,
2.5mm source-preserving labels and exact retargeted orthogonal connections.
Allow MTEXT chunk/line-break changes only after exact non-whitespace text and
source-derived9summary fields are proved. Permit only their measured text
height/width/anchor/zone changes. Paper LAYOUT must be ISO594x420/NTS;titleblock
right anchoring changes by174mm;viewport stays within paper/margins/old footer
reservation and contains every owned symbol/label/note. Compare ALL remaining
raw tags/records/handles/owners/blocks/fonts/units and E201/E602 values exactly.
Actual glyph/port/text/numeric-summary/owner/paper/unaffected-geometry mutations
must reject. Existing original E-ELECTRICAL FAIL is the RED before this repair.

RR01 fresh original node1FAIL127.44s at A-ARCH exact comparison;source1307/
dependencies verified unchanged SHA5b113fb62e61de9639653de527a4296add4a5693df5a39d4baf974ec3d11758f.
Freeze ENDED after terminal replay/read-only diagnostics before expectation
work. New diagnostic pairs every raw record in strict section/type order
after separately counting36new source-gap TEXTs and full CLASS record sorting;
all5files have0removed records/0ambiguous regions. Added TEXT36each in A-ARCH
and standalonefloor;other3files have0additions. No geometry/owner PASS implied.
Inspect scratch/phase28i-raw-record-differences.json for every actual tag delta.

RR02 titleblock:old raw ATTRIB330 references its INSERT's layout;current
DXFGenerator._draw_paper_space(line4301) explicitly assigns INSERT ownership.
Raw owner differences:88A/231E/88P/22S/121standalone ATTRIBs,550total(220E
are pointer-only;another11also move for A2paper). Do NOT normalize
current bytes or ignore330. Factor existing historical expected-content
selection without changing behavior,then add actual archived-child tests
requiring the independent INSERT parent. After genuine owner RED,correct only
the old expected330 when old value is the known layout alias;every other raw
tag and current owner remains exact. Unknown owner/compound sequence must fail.
RR03 remains full A/E/floor migration,anonymous dimensions/hatches/viewport/
scale proof and repeated fresh bytes. Existing raw assertion stays FAIL until
all authorized source-note/A2-SLD changes are independently bounded.

RR02 expected-side repair LOCAL:5actual archived-child RED7.30s before owner
migration;then8PASS8.03s including all-other-tags exact plus foreign STYLE-
owner/missing-SEQEND negatives. Correction applies ONLY to historical expected
content,never the current-output comparator. Known raw layout alias must match
the INSERT's actual owner;arbitrary330 and unclosed compound records reject.
No production serializer/geometry/value or immutable fixture change.

Whole current unitmodule27PASS1FAIL,plus combined invocation2adjacent semantic
SETUPERROR because its shell omitted DATABASE_URL(WinError1225,seed_roles).
Both adjacent real paper-space cases rerun explicitly on local55439:2PASS1.14s.
Do not report that combined invocation30PASS or treat setup errors as engine
RED. All sources/dependencies1307unchanged through executions/cold/static
audit:freezea60bcd7bc792059dfc35002d00490bbe0f2865b3fc559f995fe6b97afb0f3e88
ENDED before checkpoints. Ruff3PASS;all owned execution handles terminal.

Cold saved-byte proof:all550raw ATTRIB owners correct,5DXFs0reader errors/
0fixes. P2584/S482complete raw groups match the immutable reference after
ONLY the owner repair and independently proved prior Sfoundation correction;
GUID/class ordering allowance is unchanged from the old contract. A/E/floor
complete raw migration is STILL OPEN,not normalized away. Independent source
readback verifies6roof projections and E601/E60212circuits/38symbols/37ports-
connections/9source summary fields. All5DXFbytes plus3model/calculation/
standards proof bytes are EXACT across two independent fresh generations;
those3proofs are also byte-identical to the historical archive. ZIP container
bytes differ;whole ZIP byte-determinism is NOT claimed. No native/Cloud proof.
Receipts:phase28i-raw-{replay-red.xml,owner-final.xml,owner-paper-current.xml,
owner-cold.json};historical-owner-{red.xml,current.xml}. Goal ACTIVE;strict
original replay/full/BatchB/source/Ref80/native/exact-SHA CI/Cloud remain OPEN.

### Latest Scoped Closure - 2026-11-16

PD01-PD03:whole11modules126PASS723.00s,0FAIL/ERROR/SKIP;old2API nodes included.
Real E3API source:11rooms/33devices over2A1pages at1:50,all source boundaries/
device anchors/room names/device labels and embedded cap height>=2.5mm within
serialization tolerance. Same source rejects smaller sheets for real capacity;
actual1percent vector scaling and room-outline removal are detected. FloorPDF
2A3pages at1:75 agrees with SAME-run CAD source dimensions/labels/strokes;
1percent scaling gives4specific width/length errors,not a missing-keyword PASS.
General A0-A4paper oracle repaired after4genuineRED;unknown paper fails closed.
No production PDF renderer,calculation,geometry,scale or numeric value changed.

Separate saved-byte cold readback verifies lineage,archive payload hashes,
source geometry/dimensions and pinned veraPDF1.30.4/PDF-A2b for BOTH downloaded
PDFs(4pages);all4PNGs visually inspected. No missing/clipped source room/device
label observed. Generous E3paper whitespace is not claimed as REF visual
completion or business-document redesign. Readback has not proved every
possible white/invisible ink or overpainting mutation;whole/live gates stay.
Owned projects0. Ruff6filesPASS. Source/dependencies1307files unchanged through
test/cold/static audits,freeze8e746e25a15be0713d3873937b883f7950efd093b8b19572d312ea5199905f9f
ENDED before agent/document checkpoints. All owned executions terminal.
Receipts:scratch/phase28i-pdf-physical-final.{xml,log},physical-cold.json and
physical-final-freeze.json. The first2FAIL physical run is a new pypdf7mutation
setup issue,not engineering RED;writer attachment corrected before final126.

Independent old-node identity reconciliation in physical-cold.json:23of25
historical semantic failures now have scopedPASS;remaining2are BatchBroof full
positives.220old unexecuted remain unproven. Original CAD8still7scopedresolved/
1strict raw replay OPEN. Counts overlap and distinct source freezes must not
be added or relabelled full-current green. BatchBtyped source/Ref80/current
full registered local/native/exact-SHA CI/deploy/Cloud remain required.
Goal ACTIVE;release FAIL_RELEASE_NOT_READY. No commit/push/deploy/new gallery.

### Electrical Legacy Contract Followup - Scoped Local Repair

EL01:TestE2PhaseSplit overwrites calculation output with hand-entered45.2A/
80.5A mains unrelated to its circuits(derived15.65A/19.71A). Production
electrical_document._assert_main_current_matches and electrical_models
correctly reject these contradictions before workbook rendering. Reproduce
the two original nodes,then replace only their invalid calculation fixture
with existing recompute_panel_input(real recorded input/real calculators),
not edited totals or a bypass. Read actual CAD+XLSX using verify_panel_values,
including independent Decimal phase/current/totals and full printed cells.
EL02:legacy API header probe counts substrings in first15rows,so professional
REF CKT/AT/CB/VA columns fail despite populated source values. Reproduce and
inspect exact current columns before altering assertions. Require complete
ordered schema,actual printed values/units/phase and source-linked workbook
readback;do not substitute a lower keyword threshold or metadata-only PASS.
EL03:real exported-cell/header/phase mutations must fail after a valid
baseline. Keep calculator/format/source guards,whole related tests and final
native/exact-SHA CI/Cloud. Source numeric defect is not presumed from legacy
synthetic fixtures or a header keyword count.

EL01-EL03 scoped LOCAL:original3RED14.61s before fixture/oracle changes.
Whole five related modules89PASS269.09s,0ERROR/SKIP;real API XLSX source
readback plus real-calculator1P/3P CADcomponent/XLSX Decimal parity,complete
professional column sequences and serialized header/phase/load mutations.
Contradictory main-current1P/3P negatives remain rejected. No production
calculator/renderer/guard changed. Removed only unused io plus21inert F541
prefixes in the touched legacy file;whole-file tests included. Ruff3PASS.
Freeze36d0cc4e3d9efb64c523355687b9f098a9df47dbf276ca943ed0449f9f1d3aee
1305source/dependency files verified unchanged then ENDED. Original25semantic
failures now21have scoped reruns/4oldnodes unresolved,220unexecuted still
unproven;not a whole-suite current failure count or release/native/Cloud PASS.
Receipts:scratch/phase28i-electrical-legacy-{red.xml,current.xml,freeze.json}.

### PDF Format And Physical Scale Followup - Investigation

PD01:old E3 API test hardcodes A3 although LightingRCPGenerator.generate
explicitly tries A3/A2/A1/A0 and raises RCPLayoutCapacityError for insufficient
readable space. Baseline actual page is A1;do not merely allow every size.
Require emitted page size/metadata/source inventory,embedded physical glyph
height and actual room/device vectors at printed scale;prove smaller sheets
reject the same source for capacity and wrong scale/missing geometry fail.
PD02:old floor-plan API test hardcodes text scale1:50 while actual generator
uses source-bound fitting scale. Require actual labels/witness/stroke/physical
scale versus source maps/geometry,not a relaxed substring search. Preserve
room names,run identity and every applicable numeric/source gate.
Both old nodes must reproduce RED before test changes. A metadata mismatch
is not assumed harmless until actual geometry/readability is independently
checked. No production value/geometry/scale mutation is authorized to hide it.

Actual replay2026-11-15:2RED13.18s. E3nowA2,not olderA1;read actual per-run
source and verify capacity rather than hardcode another size. Additional
shared oracle gap:format_validators.validate_pdf_format checks only A3/A4,
silently accepting every other declared paper name. Add pinned real-native-
page UNIT negatives for A0/A1/A2/UNKNOWN before fixing that general helper;
new E3 physical reader independently measures every page/room/device/font.

PD03 actual native-page format guard RED4FAIL/1PASS3.75s;general ISO A0-A4
paper validation then5PASS3.28s. First physical API rerun2FAIL145.57s both
reach the NEW mutation setup after valid real-source readback/capacity checks:
pypdf7 rejects transformation of a reader-owned page. Attach each page to
its writer before mutating. This is a test-harness compatibility failure,
NOT a new engineering RED or a complete API PASS. No production PDF change.
Sourcefreeze b2f5caca...1307files unchanged after terminal run then ENDED.
Receipts:phase28i-pdf-{paper-guard-red,paper-guard-current,physical-current}.xml;
actual source/PDF/CAD saved under physical-current-files before assertions.

### Legacy Room Identity Contract - Scoped Local Repair

LC01:old generator fixture owners test_batch_d_boq_formulas._make_2floor_input
and test_wave_c_boq_cross_artifact._make_boq_input supply multiple room dicts
without any id. dxf_architectural_views._rcp_devices_for_floor correctly
rejects duplicate empty room identities before dimension/drift checks run.
Reproduce original nodes before edits. Complete UNIT fixture identities only;
retain physical values,full source requirements and production rejection.
LC02:source/dimension positives must prove nonempty complete room/axis/ID
inventories and exact measurements,not empty loops or swallowed parser errors.
Negative controls must start with the relevant valid baseline and identify
their actual corrupted field;full roof/source gaps may not be erased to pass.
LC03:whole affected modules and explicit missing/duplicate-room negatives;
actual PDF/XLSX readback remains separate from a dim-label metadata check.
No metadata-only test is promoted to real PDF or whole release acceptance.

LC01/LC02 scoped LOCAL evidence:original two nodes RED2FAIL5.80s before
fixture-only deterministic UUID identities. No production identity validator
changed. First whole pair23PASS1FAIL25.77s:the NEW duplicate-ID negative
expected RCP error,but DrawingSetModel correctly rejects duplicate_room_id
earlier. Corrected only that exact exception class/path/identity expectation;
missing-ID still requires exact RCP_ROOM_ID_CONFLICT. Not a production failure.
Final whole pair24PASS24.98s,0ERROR/SKIP. Room/axis inventories are complete,
every DXF DIMENSION must have exactly one unique expected ID and a finite
positive measured value;missing file/parser errors can no longer be swallowed.
Added actual two-page floor PDF source/label/stroke/physical-scale validation
and actual PDF-label removal negative. XLSX quantity-drift UNIT control now
requires a clean full-field baseline and exactly its one changed dimension;
this dict control is NOT substituted for actual workbook/Cloud acceptance.
Preserved source dimensions/BOQ values and full roof/source gaps.
Final source/deps1305unchanged SHA01b090ad78018ac92a61d5c3a8f3d3bfd945c07ec8b92809f12a2253831f4e6e;
freeze ENDED after verification. Ruff2filesPASS;all owned jobs terminal.
Receipts:scratch/phase28i-legacy-room-identity-{red.xml,current.xml},
phase28i-legacy-room-final.{xml,log} and final-freeze.json.

Independent node-identity comparison of old partial semantic25FAIL against
these24cases and both engineer ZIP cases:18old failed nodes now have scoped
PASS,7old nodes unresolved(roof full positives2,legacy electrical source2,
fixed PDF format/scale2,XLSX header1). Semantic220not executed in the old run
remain unproven. Do NOT call this7current total failures,or whole regression
green. Strict historical CAD raw replay and original source/Ref80/native/
exact-SHA CI/deploy/Cloud requirements remain OPEN;Goal ACTIVE.

### Engineer ZIP Source Completeness Repair - 2026-11-15

EZ01 actual RED:original semantic engineer ZIP409 reproduced1FAIL121.86s,
0ERROR/SKIP. Retained real metadata/input at scratch/phase28i-engineer-source-
red-files/test_zip_opens_engineer_0/engineer-source-diagnostic.json. Exactly9
sanitary fixture rows have source_status=needs_data;all required values and
source_ref.source_table are present. Electrical has no incomplete rows;
sanitary aggregate76.32percent. This is not missing electrical load numbers.
Upstream calc_sanitary.add_fixture emits row.source_status=derived_preliminary
and real bim.rooms/profile refs without duplicating status inside source_ref.
place_sanitary_fixtures adds bounded source-room coordinates and placement
policy. sanitary_route_model._normalise_fixtures(line718) reads ONLY status
inside source_ref,ignoring the calculator's row status. Its old no-coordinate
fallback had marked inferred placement preliminary;with explicit solver XY
that fallback no longer runs. materialize_mep_results persists the incorrect
needs_data,then ledger/export correctly retain it and package correctly blocks.
Root repair:consume declared row status ONLY as fallback when source_ref has
no status. Explicit ref needs_data must still dominate;missing status/source
must remain incomplete. No engineering number/coordinate/default changes or
promotion to verified. Original persisted needs_data refs/exports stay intact.

EZ01 RCA IDENTIFIED;EZ02 LOCAL FIXED. Existing actual input fixture is reused,
not copied:phase28i_wet_final_crop_actual_input_20261115.json SHA90aeea67... .
New source-bound status tests had3FAIL/3PASS4.16s before the two-line fallback
repair;no core mocks. Whole five related modules116PASS106.88s,0FAIL/ERROR/SKIP.
Each original ZIP API case now separately passes:123.12s and119.09s. The
enhanced first case verifies actual package bytes,manifest hashes,100percent
electrical/sanitary and9fixture statuses remaining derived_preliminary.
Source/dependencies1305files unchanged through all final tests/cold/static
checks:freeze SHAfc3a79737586f897e5f3bc698f5a90b23a7bc33c578717d1f1a1cf93208ca5a8.
Freeze ENDED after final verification before agent/document checkpoints.

Separate saved-byte cold process PASS:50unique ZIPentries,21document records,
all32CADpayload hashes,6DXFs with0reader errors/0fixes,8XLSX opens and all8PDFs
(26pages) validate pinned veraPDF1.30.4/PDF-A2b. Original saved input hashes
unchanged;owned test projects0. This proves parser/package/PDF-A scope,not
business document accuracy,native AutoCAD/browser/Cloud or all20PDF types.
Ruff4files/Mypy252PASS. Receipt paths:scratch/phase28i-fixture-source-status-
{red.xml,local.xml,freeze.json,mypy.log},phase28i-engineer-source-{red.xml,
current.xml,cold.json,cold.verapdf.xml},phase28i-engineer-manifest-current.xml.
The first incomplete related-run attempt was stopped after6setupERROR markers;
it had no terminal JUnit and no engineering RED/acceptance. The final116run
explicitly selected isolated local55439. No Neon/production DB incident inferred.
Only ephemeral test auth locals were redacted from original RED log/XML;
failure counts,traceback and source evidence retained. No secrets in checkpoints.

EZ03 SCOPED LOCAL API/COLD PASS;fresh full registered real Brief/source/parity,
native/exact-SHA hosted/deployed Cloud/live still OPEN. The100percent gate,
missing-status/source controls and stored explicit needs_data refs are not
weakened or backfilled. No source numeric/geometry/scale/default changes.

### Earlier P702 And SLD Scoped Checkpoint

Latest2026-11-15:Goal ACTIVE,release FAIL_RELEASE_NOT_READY. Seven of the8
original CAD failures have scoped rerun evidence;strict historical raw replay
remains OPEN. This is not a full regression/Ref80/native/hosted/Cloud verdict.
P702source/numeral closure809PASS;SLDreadback/full-package95PASS;ceiling-source
negative module43PASS. Counts overlap and have distinct source scopes;do not
sum them. Fresh actual1P/3PAPI2PASS269.48s+cold auditPASS,each18circuits/
32payloads/41sheets/6rawDXFs/21face+10region+21opening views;PDF-A2b1.30.4,
installed frontend reader,owned projects0. Mypy252/Ruff8PASS.
Receipts:scratch/phase28i-p702-sld-scope-audit.json and api-cold.json.
Runtime manifest15f18da1...was unchanged through API/cold;only the documented
ceiling-test correction followed it. All jobs terminal and freezes ENDED before
checkpoint edits. No commit/push/deploy or new native/gallery claim.
Whole diagnostic baseline4033PASS8FAIL and partial semantic1505PASS25FAIL
are historical before these repairs. Semantic220unexecuted;unit/API registered
lanes not executed due two actual host shutdowns. Current whole suite remains
required. BatchBcomplete-source/schema,original source/Ref80 scorecards,
all native/exact-SHA CI/Cloud gates stay OPEN. EngineerZIP409 was still open
at this earlier checkpoint;see EZ01-EZ03 current repair evidence above.

### Earlier Source-Context Checkpoint

Current final-crop source checkpoint2026-11-15:Goal ACTIVE;release FAIL_RELEASE_NOT_READY.
RCA:src/docs/outputs/PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md.
All3historical wall/opening placeholders are now real source-to-ink tests:
21A/E/P/floor views(11cropped),10full closed material-region views,all source
wall/opening IDs,thickness/apertures/geometry/XDATA and25real ink mutations.
Initial150PASS286.74s before final-crop production repair is historical.

New actual API1PASS1FAIL exposed P703missing600mm:final dimension framing
moved crop25mm beyond the source selector. Exact captured-input RED1FAIL88.52s,
then runtime-reader deletion RED1PASS1FAIL97.03s preceded both bounded repairs.
Final context imports only real newly relevant walls/hatches/complete joinery;
Source positions,scale,numbers,budgets and geometric PASS criteria stay intact.
Runtime truth also checks final crop;malformed final bounds fail closed.

Whole related890unique cases:887PASS3FAIL427.23s,0ERROR/SKIP. All new source/
crop/runtime controls pass. Three stale non-power-A3 expectations hit the
previously authorized E601A2/NTS contract;unchanged contract SHA was proved.
Exact test-only correction3PASS5.16s;do NOT relabel the old890run green or
call these separate results a current full regression.

Fresh actual1P/3PAPI2PASS361.74s,exit0;independent saved-byte cold audit PASS:
each18circuits/4disciplines/41sheets/32payloads/6raw-DXF roundtrips and21/10/21
plan-source views. Same downloaded SLDs validate pinned veraPDF1.30.4/2b
DIRECTLY in API tests and cold audit. Source/CAD/PDF/ports/metadata/frontend
reader agree;owned projects0. No native/browser/Cloud acceptance claimed.
Receipts:scratch/phase28i-wet-final-context-{final.xml,sld-policy-fixed.xml,
api-current.xml,api-cold.json}. Frozen1305files SHA256
bafeca61251758a78493905dbd73084cab53e13f21fec3aa45a3c2035512f17e
verified unchanged through API/cold audits. Runtime/deps identical to890run;
only2test files changed. Freeze ENDED before checkpoints;all owned jobs terminal.
Mypy252/Ruff PASS. Actual failed input is one pinned regression fixture.

Old BatchB20PASS2FAIL remains OPEN:complete declared source is still required;
do not invent source,erase gaps or narrow full PASS assertions.
DI03-DI06 have bounded LOCAL/API evidence,not native/Cloud/Ref80 closure.
Original source/Ref80/current full regression/fresh native/exact-SHA hosted/
Cloud/live and hydraulic/catalog safety remain OPEN. No commit/push/deploy.
Business redesign/pricing/human CADediting remain deferred;counts overlap.

### Fixture Baseline And Retained Raw Evidence

### BatchB Engine Capability Dependency - 2026-11-15

#### BB02A Plan-Geometry Source Consumer - 2026-11-16

Current frozen surrounding run:314PASS4FAIL129.36s,0ERROR/SKIP at
`scratch/phase28i-roof-drainage-source-final.xml`. Freeze2cdc0898...1312files
verified unchanged after terminal execution,then ENDED before further edits.
Two new visibility controls correctly reject the whole hidden roof boundary;
their test expected the narrower drainage error prefix. Correct that exact
classification,not the visibility gate. Two other failures are genuine report
R16-A301-1 transport failures,not a drainage-renderer regression:
`geometry_loader.RoofPlane.floor_id` and snapshot hydration retain the source
UUID/null,while `exports._map_dxf_composition` emits no `floor_id` key at all.
The existing recorded-input tests prove both nullable and real-existing-floor
cases RED. Preserve explicit nullable association in the DTO; validate any
nonnull FK against real composition floors; never choose a floor by height.
Missing/null legacy association must retain its previous semantic hash,while
an actual assigned/changed floor must remain hashed. Add RED hash/invalid-FK
controls before those product changes. This proves ownership only,not bearing
or a structural roof-to-floor connection. Original source fixture stays exact.

RCA before implementation: `exports._map_dxf_composition` already deep-copies
roof properties; no new database table is needed. `DXFRoofInput` retains those
properties, but `_draw_solved_roof_plane` never consumes a drainage layout and
the solved branch skips the legacy drainage code. Legacy centre-to-outlet lines
and an entire boundary gutter are not a valid substitute for source-bound
eave gutters and face-specific runoff paths.

Acceptance for the additive `properties.drainage_layout` contract:

- BB02A-R1: versioned, explicit mm plan coordinates, exact roof-plane ID and
  frozen geometry hash; retain source status/provenance. Missing contract has
  exactly the existing output; invalid declared contract fails with a field
  path, never silently falls back. Canonical model validation must see it.
- BB02A-R2: supplied gutters follow real eaves; outlet centres lie on their
  referenced gutter; each real roof face has exactly one supplied flow path
  terminating at its own outlet, inside that face, never travelling uphill
  against its source fall direction. Reject nonfinite/duplicate/foreign IDs,
  units, wrong host, missing faces, zero lengths and invalid diameters.
- BB02A-R3: draw the declared geometry and actual outlet diameter without
  changing roof faces, levels, scale, hashes or source. Saved-DXF readback
  compares all actual paths/centres/radii and source bindings independently.
- BB02A-R4: this is PLAN GEOMETRY ONLY. Existing hydraulic-capacity and
  structural NEEDS_DATA must remain; no rainfall, outlet capacity, member
  sections or engineer approval is invented. This additive consumer is a step
  toward BB02, not closure of the two original BatchB full-positive failures.
- BB02A-R5: real RED against the current contributor before production edits;
  current affected modules, source-negative tests, static checks and no-source
  saved-byte compatibility required. Hosted/native/full acceptance remains open.

Owned implementation boundaries: the shared roof-source validator, existing
architectural contributor and drawing-set validation; tests stay with the
existing roof/source unit module and CAD lane. No vendor, old fixture, archive,
engineering calculator formula or route-budget change is authorized here.

Current source inspection changes the earlier fixture-only diagnosis:
dxf_architectural_views.py::_draw_solved_roof_plane(line1363) unconditionally emits
ROOF_DRAINAGE_NEEDS_DATA and ROOF_STRUCTURE_NEEDS_DATA for every solved roof.
The frozen path has no validated structural/drainage source-consumption
contract that can make those inputs complete. Its plain legacy branch draws
drainage from other fields,but switching a positive test to that branch would
not prove solved-roof completeness or structural source and is NOT a fix.
solve_rectangular_roof explicitly does not supply drainage sizing or structural
design. Do not delete its immutable coordination gaps or insert assumed members.

BatchB::test_cad_quality_oracle_passes and ::test_cad_quality_oracle_requires_paired_pdf
therefore depend on real feature/source closure as well as a complete unit
fixture. Existing RED and full PASS assertions remain intact;no product/test
change for these2cases is authorized merely to make the counter green.
BB01:complete source-backed floor/storey/fascia/opening contract,independent
coordinates/quantities and wrong/missing-source negatives.
BB02:versioned typed roof structural/drainage inputs through engine/schema/
export with real provided members/outlets and required calculation/provenance;
renderer and readers must consume that source,not invent it from the reference.
BB03:preserve missing-input disclosure/FAIL for actual unsupported sources;
only complete independently checked sources may satisfy full positive gates.
All3remain in the original CAD/source Goal,not waived or marked deferred.

Context:CodeGraph canonical BatchB _make_input38 and actual DXF/roof paths;
BM25 ctx_d2a7a9e86c_0002,ctx_f01be72ff2_0240,ctx_2997292120_0026;
read current roof-source RCA and preserved BatchB failure scorecards.
Next,execute every current registered CAD/semantic/unit/API partition on one
frozen runtime/dependency set to collect remaining independent regressions.
Use existing local CAD runner bounded2workers;other partitions sequential to
avoid database lifecycle conflicts. Explicit isolated local PostgreSQL55439,
real pinned validator/frontend dependencies;no mocked API/Cloud or new skips.
Diagnostic failures do not authorize deployment or a full-green claim.

Read-only transport followup while the full run is frozen:exports.py1110+
deep-copies plane.properties and transports downspout_positions from metres to
millimetres. The legacy renderer reads properties.drainage_type directly;its
absence as a separate top-level field is NOT a confirmed transport defect.
draw_roof_plan_view1510calls _draw_solved_roof_plane then continues,bypassing
the later drainage consumer entirely. Current real API plane has empty
downspout_positions and no rafter/truss/member calculation source,so neither
geometry nor sizing may be invented. GeometryData.RoofPlane's default drainage
type is not evidence of user/engineer-provided drainage. Preserve these source
distinctions in BB02 tests and implementation after the frozen run finishes.

#### BatchB Independent Source Inventory - 2026-11-16

The two ORIGINAL positive nodes were executed again, not replaced or weakened:
`scratch/phase28i-batchb-source-frozen.xml`:2FAIL15.88s,0ERROR/SKIP.
The1311file/dependency baseline
`scratch/phase28i-batchb-source-baseline-freeze.json` verified unchanged after
both nodes and the separate real-export diagnosis finished. The earlier
unfrozen reproduction is historical corroboration, not frozen evidence.
Complete source and failed criteria are retained once at
`scratch/phase28i-batchb-source-contract-current.json`; its source is explicitly
declared UNIT input, not a persisted project or a Cloud export. The diagnostic
checks that generation does not mutate that input. It is not release proof.

| Actual failing views | Missing source/consumer | Required closure; prohibited shortcut |
|---|---|---|
| ELEV-SOUTH/NORTH/WEST/EAST | `DXFFloorInput.slab_thickness_mm`, floor outline/profile and wall-to-storey junction; current declared volumes supply no slabs | BB01: independently check supplied slab spans, thickness, FFL and wall tops in all four projections. Do not infer a structural floor from the roof envelope or adjust wall heights to conceal a junction. |
| Same four elevations | `properties.edge_trim` absent | BB01: consume `build_roof_edge_trim` output with declared drop/provenance and matching solved-geometry hash; independently compare each visible fascia face. Do not insert an unreferenced edge depth in the renderer. |
| Same four elevations | No `floor.openings` in this UNIT source; scorecard `source_openings` fails | BB01: complete independently declared host/offset/width/sill/head/assembly sources and check actual projected aperture geometry. Do not add invisible marker text or infer windows from a reference image. |
| Same four elevations | Preserved `properties.gaps` creates `ELEVATION_ROOF_SOURCE_GAP` with unresolved entity status | BB02/BB03: close the specific source dependency, retain unresolved gaps otherwise; do not clear the list to green a full-positive assertion. |
| ROOF-PLAN | `ROOF_DRAINAGE_NEEDS_DATA`, `ROOF_STRUCTURE_NEEDS_DATA`; drainage criterion has no gutter/downspout/flow ink | BB02: typed source-bound structural/drainage consumer and independently checked geometry/calculation references; missing sources must still fail/disclose. |

CodeGraph canonical symbol was explicitly filtered to
`src/backend/app/services/generators/architectural_plan_geometry.py`:
`elevation_storey_projection`341-412. Historical scratch copies rank first in
unfiltered graph queries and are not implementation authority. Current
`draw_elevation_views` consumes that projection and `edge_trim`; thus those
two missing fields in the UNIT source are not evidence that export dropped
existing values. Current `brief_materialization._ensure_roof_plane` already
creates edge trim and records provenance before freezing a new real run.

Catalog inspection:the actual `geometry_type_catalog_seed_v1.json` roof entries
provide material/form/slope/overhang and a gutter type, but NOT structural
member sections/spacing, outlet positions, rain intensity or gutter/downpipe
capacity. `sanitary.rainwater_flow` and `manning_flow` are existing calculation
primitives, not evidence that a roof has a complete connected design. The
rectangular roof solver explicitly disclaims structural design/drainage sizing.
Do not turn these catalog defaults or function availability into project truth.

Context receipt:canonical CodeGraph status2664files with one new scratch
diagnostic pending;docs graph515nodes/6491edges;BM25 freshness exit0,
chunks `ctx_abae226f8f_0030`, `ctx_b765a2a456_0031`,
`ctx_cb1982dfa1_0002`. Read roof adapter source packet, active plan/Goal,
third-party reference policy/manifest, CAD quality/live/review contracts and
the original issue sections. No production/test/fixture/CI edit in this
diagnostic step. Existing source/ref/scale/full/native/Cloud requirements remain.

Registered execution continuation uses the SAME current frozen runtime and
Python3.12.15:semantic group8 and unit groups1-8 have been started with explicit
isolated local database configuration and the real pinned PDF/A validator.
Results must be read from terminal receipts/JUnit and independently audited;
RUNNING/collection or this paragraph is not a PASS. Earlier interrupted
semantic results must not be combined across changed source/dependencies.
Post-reboot local PostgreSQL55439 was restored from its existing data directory;
`pg_isready` reports accepting connections. This is not a Neon/Cloud repair.

#### FR05 End-To-End Wet Frame Handoff RED - 2026-11-16

Terminal semantic8:221PASS1045.38s,0ERROR/SKIP,not the whole semantic suite.
Terminal unit1:286PASS1FAIL776.78s,0ERROR/SKIP. Source/dependencies match
before/after in both real shard receipts under
`scratch/phase28i-current-registered-source/`. The failing original font-adoption
test retained its real generated ZIP. Its actual failure is architectural
context49versus43in P-702,NOT missing font assets.

Independent readback of that SAME ZIP finds every wall intersecting the
delivered final crop present with its exact source identity and coordinates.
`verify_cad_package_truth` nevertheless reports `final_crop_mm=null` and49/43.
RCA:the top-level gate calls `_verify_plan_coordinate_parity` with immutable
`package_contract.files` (not delivered sheet summaries). That contract has
no `viewport_crop` final frame. The reader's final-frame branch consequently
never executes in this real call, although direct helper tests supplied a
delivered summary and passed. It compares the provisional source crop instead
of the plotted final frame. This is a real end-to-end oracle defect, not proof
that six required current-view wall edges disappeared.

Actual P-702 provisional bounds:[1272,6975,4472,10775]mm;delivered final bounds
approximately[1272,7000,4472,10800]mm at1:25. Do not special-case these values
or this sheet ID. Read the actual active viewport's source-bound frame and
validate its mode/source identity/finite ordered coordinates;retain canonical
source crop and physical viewport checks. Require full ZIP truth PASS and
independent final-frame evidence;deleting a wall inside the actual final crop
or forging invalid crop metadata must still fail through that TOP-LEVEL gate.
No source geometry,profile,scale,fixture archive or engineering value may change.

At the already approved dependency-wise RCA/RED boundary,the baseline
supervisor was stopped intentionally after this confirmed defect. Unit2 was
interrupted with no terminal receipt/JUnit;unit3-8were NOT EXECUTED. They are
NOT PASS and must all run after repair. The untouched logs/terminal unit1and
semantic8receipts remain. All owned shard processes are now absent and the
1311file/dependency freeze verified unchanged before ENDING it for TDD/repair.
This is an incomplete diagnostic baseline,not a full-regression exception.

### Current Full-Run Replay Difference - 2026-11-15

SECOND INTERRUPTION:actual Windows6006stop11:22:58,new boot16:32:25and6005
start16:32:36. Both tool handles and actual owned OS processes are absent;
semantic8has partial dots/FAILs but NO terminal receipt/JUnit. Unit/API never
started. Existing1305file/dependency freeze verification exit0after reboot.
Independent interruption-audit.json validates all7terminal semantic receipts,
same inventory/source/dependencies,disjoint complete phases/JUnit for1530of
1750cases:1505PASS25FAIL,0ERROR/SKIP,220unexecuted. CAD remains independently
complete4033PASS8FAIL. Overall FAIL_INCOMPLETE,not a completed regression.
All owned jobs terminal/missing;freeze ENDED after these verification/audits.
Use the already authorized dependency-wise RCA/RED order for bounded P702
repair now;do not repeat obsolete whole diagnostics before every known fix.
A whole current regression and native/exact-SHA hosted/Cloud gates remain
mandatory. Old receipts cannot be rebound to the repaired runtime.

P702fresh RED after reboot:2FAIL17.95s at the actual2000numeral/wall collision
for0/90degree controls;old1305file/dependency manifest unchanged before/after.
First bounded closure repair reruns numeric framing after adding actual source
context,retaining monotonic source selections to avoid duplicate import. Its
whole6case run remains4PASS2FAIL23.79s:the numeral moved clear but final crop
shifted from bottom6975to7000mm,four initial context wall copies end at6975
and now sit outside final crop while protruding into viewport padding.
Pruning only newly imported copies did not fix this:4PASS2FAIL22.93s under
verified0bc750f9...source freeze. Those four were INITIAL selection copies,
not added ones. Final source selection must prune only projected wall/hatch
copies wholly disjoint from the final declared crop,whether initially selected
or added. Keep conservative obstacles until numeric layout converges;never
remove a wall intersecting final crop or mutate source/model/measurement data.
Existing independent source readback/deletion negatives must still pass.
Final P702closure6PASS24.99s,then strengthened independent clipped source-wall
multiset/status/owner comparison and4actual deletion/move/duplicate/wrong-ID
controls. Whole9related modules+2actual-source semantic tests809PASS255.52s,
0ERROR/SKIP;1305file/dependency manifest7f675bd3...verified unchanged.
P703new-context preservation and runtime deletion negatives remain passing.
This is a scoped repair,not the missing full/unit/API/hosted/native/Cloud gates.

SLD RCA/RED:four exact original calculator solar/CT variants now reproduced
through actual E601component drawing+discipline export,4FAIL13.21s solely
SLD_BLANK_COLUMN_IS_NOT_GLYPH_INK(actual wire-label count1). Symbols/ports and
source mutation guards pass. _sld_geometry_metrics uses _entity_bounds(MTEXT),
which includes the entire6500mm declared column,not just words. Independent
font/segment readback confirms wire crossing blank column after the last glyph.
Repair the readback to use measured word boxes transformed by actual MText
attachment/UCS;do not move source symbols/wires/change scale or add an ID-based
exemption. Keep conservative nominal box behavior if no word is measurable.
Require actual caption-on-wire negatives at0/90/180/270degrees for every
variant,plus original whole-package4case regression after the bounded repair.

SLD bounded verification95PASS258.39s includes all4original whole-package
solar/CT regressions,4new exact-source component cases and16actual caption
wire-intersection controls at0/90/180/270degrees(expected exactly1bad label).
All4before/after component DXFs are byte-identical;this changes readback,not
their geometry or source values. Fresh1P/3PAPI2PASS269.48s and cold saved-byte
audit PASS:each18circuits,32payloads,41sheets,6rawDXFs,21/10/21plan-source
views,pinned veraPDF1.30.4/2b and actual installed frontend reader;owned
projects0. Source/dependencies15f18da1...unchanged through those audits.
Mypy252/Ruff7files/git diff --check PASS. All owned executions now terminal;
freeze ENDED before further test-only ceiling correction/checkpoint edits.

Ceiling negative correction RCA:paired actual UNIT export readback proves
with_finish already FAILs exactly ELEV-SOUTH/NORTH/WEST/EAST and ROOF-PLAN.
Their absent opening/roof-drainage source is real;the test must not require
those failures to disappear when removing a ceiling finish. without_finish
adds exactly RCP-F1/F2(unresolved source/entity),retaining the5roof failures.
Strengthen the test with explicit baseline roof criteria,exact added RCP
failures,unchanged roof failure status/criteria,and absence of both actual
RCP_FINISH entities and UNIT material text. No production/schema/value change,
new fixture material,blanket verdict waiver or BB02source closure is implied.
Diagnostic:phase28i-ceiling-negative-source-diagnostic.json. Initial inline
import used the wrong tests namespace;that invocation error is not CAD RED.

Recovery checkpoint2026-11-15:the original session87073is now missing and no
owned runner/pytest process remains. CAD1-6have terminal JSON/JUnit receipts:
3022PASS7FAIL,0ERROR/SKIP;CAD7/8terminated1073807364without receipts/JUnit.
Semantic/unit/API have no execution receipts;empty log files are NOT tests.
Windows System log independently confirms shutdown.exe events1074at05:40:49
and05:52:49,EventLog6006stop06:13:02,then6005start07:43:56;OS last boot07:43:45.
Thus the missing processes/localPG and incomplete runs coincide with an
actual host shutdown/restart,not evidence that their assertions passed or
that Neon/Cloud failed. Original failure logs remain intact.
Full1305file/dependency manifest verification exit0 proves
unchanged source. Restarted only the existing isolated localPG55439 after
confirming no listener;pg_ctl exit0 and actual listener14632observed.
New owned session56227runs the missing CAD7/8into cad-recovery,then registered
semantic8/unit8/API4serially. No rerun of terminal CAD1-6;no copied receipts,
source/test/CI/dependency change,Cloud claim or suppressed test.
At09:19CAD8terminated506PASS1140.35s;CAD7terminated505PASS1FAIL1003.25s.
Independent cad-execution-audit.json then proves all4041collected cases
executed exactly once/disjoint,12123setup/call/teardown events,4033PASS8FAIL,
0ERROR/SKIP/XFAIL,identical source/dependencies across original6/recovered2.
Audit exit1 correctly retains FAIL. Source-state digest187c72ed... differs
from the serialized freeze-file digest29c37d8c... by definition,not drift.
The8FAILs comprise4SLD box cases,2P702ink cases,1historical raw replay and
1ceiling-finish negative whose exact failed-sheet list now includes legitimate
roof source gaps. Inspect those gaps independently before any expectation
update. Semantic8/unit8/API4are RUNNING/remaining,not yet complete acceptance.

Additional REDs from the six terminal partitions,not just stale replay bytes:
- Four solar/CT variants of test_dxf_sld_uses_the_same_topology_symbols_and_connections
  fail sld_wire_label_collision_count==0(actual1).
  fit_sld_symbols_to_paper uses a fixed panel_bus label offset/6500mm MText
  width before retargeting neutral/ground connections. Read-only inspection
  of the saved real replay finds that caption's declared box intersects
  EDGE-NEUTRAL/EDGE-GROUND-BUS. This box evidence alone does not distinguish
  painted glyphs from blank MText width;measure actual glyph/rendered ink
  before deciding between a presentation repair and a reader correction.
  Followup on the saved replay:ezdxf WordSizeDetector with canonical font and
  actual MText UCS yields3word boxes ending x1673969.4642857143,whereas the
  declared6500mm box ends1676600. Every one of the5segment/box intersections
  misses all3word boxes. Thus this replay has blank-column box intersections,
  NOT confirmed glyph collisions. Reproduce the exact4solar/CT sources and
  require independent painted-word negatives before changing the SLD reader;
  do not insert a panel-specific exemption or globally ignore wide captions.
- P7020/90degree actual final-ink controls fail dimension_geometry_collision_count
  (actual1,text2000). Saved P702DXF proves room-6-width text intersects real
  wall29e25311-438d-45f4-84ac-3db1c9040b3a at y6900,x1872..3872;independent
  Shapely line/text-box intersection is nonempty,clearance0paper-mm.
  _complete_wet_room_final_context adds missing wall ink AFTER both numeric
  layout passes;the numeric planner never saw that final wall obstacle.
  Fix must close source context and annotation framing together,without
  dropping the wall,moving measurement points or weakening collision tests.
Read-only diagnostic:scratch/inspect_phase28i_full_current_ink.py;receipts
full-current-20261115/{p702-ink,e601-replay-ink}.json. It initializes the actual
canonical CAD font;earlier uninitialized diagnostic output was superseded,
not used as test acceptance. Production/tests remain frozen during recovery.

Semantic1terminal211PASS4FAIL792.95s,0ERROR/SKIP;other semantic/unit/API
partitions remain required. Three failures enter DXF generation before their
intended BOQ/floor-Z assertions:BatchD::_make_2floor_input and
WaveC::_make_boq_input declare multiple room dictionaries WITHOUT IDs.
_rcp_devices_for_floor correctly rejects duplicate/empty polygon identity
(RCP_ROOM_ID_CONFLICT at dxf_architectural_views.py819). Do not loosen that
production source guard or claim this traceback proves a bad floor-Z value.
Complete these declared UNIT fixtures with distinct source IDs/ownership and
retain every dimension/formula/missing-proof negative after successful setup.
Fourth failure:test_pdf_electrical::TestE3LightingPDF::
test_e3_lighting_rcp_has_fixture_and_room_content hardcodes A3,but downloaded
bytes are2383.937x1683.78pt(A1). LightingRCPGenerator.generate explicitly tries
A3/A2/A1/A0 for readable-capacity overflow. Verify the actual source,page-size
metadata,painted font sizes/scales/labels and that approved capacity path
before changing only this stale A3 expectation;no global format waiver.

Semantic2terminal212PASS5FAIL950.90s;three more BatchDcases fail the same
missing-room-ID fixture before their intended assertions. Floor-plan PDF
test hardcodes visible SCALE1:50 rather than measuring the actual source/
paper transform;do not alter production scale to appease that string check.
Load-schedule test scans rows1..15for3English keyword fragments,but current
reference-derived panel headers use CB/BKR/AT/VA and merged headers. Inspect
actual cells/model values and strengthen that contract before classifying it
as stale;do not replace it with a generic nonempty-workbook assertion.
Semantic3terminal217PASS1FAIL1212.87s:the already open BatchBfull-positive
source-completeness problem,not a new waiver or completed BB02implementation.
Semantic4terminal216PASS3FAIL900.00s:two WaveCmissing-room-ID fixture failures
and actual EngineerZIPdownload409(code cross_artifact_mismatch),whose parity
check reports actual_source_completeness_100_pct failure. The failing response
does not identify missing fields;their RCA is still OPEN,not assumed fixture-
only. cross_artifact_trace.py::_source_completeness requires source_table and
nonempty required fields;package_bundles.py280+correctly enforces its verdict.
The semantic shared design_run fixture materializes/executes a real localDB
run directly from a minimal spec and may reuse an active standards profile;
do not invent source or weaken the completeness threshold to force a ZIP.
A read-only followup found no active matching SLD/PIPEexport rows after normal
cleanup(empty engineer-active-source-diagnostic.json). That is NOT a retained
trace of the failed project. Reproduce/capture exact per-field lineage after
the frozen full run;compare a fully supplied actual Brief/API case as well.

Registered4lanes/28partitions run on frozen1305source/dependency manifest
scratch/phase28i-full-current-20261115/source-freeze.json,
SHA29c37d8c0f850314ce2612fba43fe5e6ce33d0a60f8c21ad849cc93ac37e0d0a.
At this checkpoint CAD1TERMINAL502PASS1092.15s and CAD2TERMINAL502PASS1FAIL
1266.72s;remaining partitions still execute. Do not treat this partial state
as completed execution. No runtime/test/AGENTS/CI/dependency/HEAD edits allowed
until the owned orchestration and independent audits finish.

Exact RED:test_phase28i_actual_routing_work.py::
test_actual_failed_source_replay_preserves_reference_cad_and_numeric_proofs,
raw A-ARCH byte/content equality with immutable e5d282f5...routing fixture.
New compact raw diagnostic replay-diff.json under the full-run directory
shows36additional TEXT records in A-ARCH and its standalone floor:24
ELEVATION_ROOF_SOURCE_GAP and12SECTION_ROOF_SOURCE_GAP notes. Header HANDSEED
changes by36;content-derived GUIDs differ. Other discipline record/marker
counts alone cannot prove their geometry unchanged. Source drawing model,
calculation_truth_audit.json and standards_report.json are independently
byte-identical to the archived reference;their SHA256s are in the diagnostic.

This is NOT permission to drop raw comparison or waive arbitrary owner330,
geometry,scale,fonts,units or values. After the whole frozen run,inventory
every raw/geometry difference;bind each permitted change to approved source
gap-note/A2-SLD recipes or the actual ATTRIB-owner root repair. Existing
historical SLD expectation helper only accounts for an earlier header move,
not the later full9field source-note contract. Keep all unaffected geometry,
calculation/standards proof bytes and fresh-repeat determinism assertions.
Do not regenerate/replace the immutable archive to manufacture a baseline.

Orthographic followup:the attribute-only diagnostic does NOT contain polyline
vertices or hatch paths. A separate native LWPOLYLINE readback compares all88
orthographic polylines to each view's actual ground datum:every point,width,
bulge,closed flag and elevation matches(1e-7mm diagnostic coordinate tolerance).
The88includes17wall regions and window/frame/roof/slab/section geometry.
This proves rigid ground-relative geometry for those polylines only;raw
handles/owners,hatch paths,dimension blocks,viewports and paper scale still
need their own exact checks. Never infer whole-CAD equality from the earlier
710matching model attribute dictionaries. Compact evidence is in replay-diff.

The2current BatchB assertions still require full PASS for an incomplete
declared UNIT house. Canonical solver serialization now satisfies roof schema
and geometry hash checks,without removing its engineer-input gaps. Full
scorecards correctly retain slab/storey/fascia/structure/drainage gaps.
Do not treat this as an archive-format geometry regression:the independent
same-CAD-bytes v2/v3 replay reproduced identical original dimension failures.
A genuinely complete source-contract positive remains required;do not simply
change the assertion to a narrower gate,remove auxiliary sheets or alter
production readiness criteria. Current negative controls still catch missing
exterior wall classification and missing roof geometry.

Earlier22case log/JUnit:phase28i-batch-b-solved-current.{log,xml}.
Raw scorecard:phase28i-batch-b-solved-scorecards.log.
Earlier1302file freeze SHA256:
5bb2f6bb855c48b8791dfd5e09d26305f3d50cccac34afe9d787558c9fcc55b0.
Independent unique-case/source/dependency audits PASS;all owned jobs terminal.

Earlier raw failures retained,not overwritten or counted as current acceptance:
- phase28i-document-integrity-current.{log,xml}:653PASS3FAIL798.09s.
- phase28i-document-integrity-final.{log,xml}:173PASS2FAIL322.38s.
- phase28i-batch-b-complete-current.{log,xml}:20PASS2FAIL51.31s;
  raw legacy roof fields lacked properties.solved_geometry.
- phase28i-archive-batch-b-root.log:same drawing bytes across manifestv2/v3.
- phase28i-batch-b-elevation-source-diagnostic.log:missing roof profile.

Cold API audit independently reopened the downloaded bytes,no regeneration.
Verified all32payloads,all41sheet descriptors,18source circuit values/ports,
CAD truth and pinned PDF/A per1P/3P;owned projects0via read-only local DB query.
Raw dependency startup messages are retained in
phase28i-integrity-cad-api-cold.log;structured receipt cold.json excludes only
those known startup lines after strict parsing. The initial receipt was stdout
with those messages,so direct JSON parsing failed;not a product/test failure
or rerun. Actual cold audit process exit0;no rules/errors suppressed.

### Execution History And Remaining Work

DI04-DI06 continuation contract2026-11-15 BEFORE test/production edits:
at that baseline,the three historical names skipped unconditional assertions although
WallContributor/OpeningContributor consume persisted composition wall_segments
and openings. Their stale skip reasons are not evidence of absent production
capability. First capture three missing-coverage REDs,not a claimed geometry RED.
Independent readback must use source composition millimetres/IDs,not the lossy
geometry_data metre summaries or producer wall_face_segments/opening helpers.
CodeGraph exact src wall_face_segments721 and contributor934/968 inspected;
BM25 ctx_c30ca6f8c4_0022/ctx_942c0c47a0_0000 route prior source-selector defects.

- DI04: independently subtract source host/explicit-adjacent apertures from
  each actual wall rectangle; compare both faces/endcaps and thickness against
  saved ink,with no duplicate/unknown/missing source instance. Coincident
  source aliases must be accounted for explicitly,not silently discarded.
- DI05: polygonize actual full-plan wall-region boundaries; require no open
  ends/cuts and source-equal closed material regions,including exterior walls.
  Intentional door/window gaps and disconnected wall regions are not defects;
  never create a bounding-box wall around landings to close a naive loop.
- DI06: verify every opening ID,host,room,layer,status and actual window/door/
  passage geometry;source swing/radius/endpoints must agree. Missing swing
  remains explicit needs_engineer_input,not an invented arc or skipped opening.
- Check all standalone floors and all packaged A/E/P plan contexts,including
  detail/zone visibility. Read actual floor-scoped layers/sheet IDs,undo only
  declared presentation translation and source clockwise bearing. A-WALL on
  A-401 is elevation,not the floor-plan A-WALL-F1/F2. Full-plan closure and
  deliberately clipped views have distinct acceptance;do not demand a cap at
  a paper viewport cut or mistake a crop for permission to lose visible ink.
- Every mutation starts with an independently passing unmodified archive,
  outside pytest.raises. Delete face/endcap/opening,move/resize/duplicate ink,
  alter IDs/host/room/floor and mutate only a copied context. Require exact
  rejection category and source/file/sheet identifiers,not any generic error.
- Register real tests in CAD and semantic lanes and actual API readback.
  Local captured-source replay is not native/Cloud/Ref80 acceptance. Existing
  BatchB2FAIL remains OPEN;no production change until a genuine output RED.

Coverage RED now executed3FAIL1.83s,0ERROR/skip,exit1,with exact original names
and CURRENT_WALL_OPENING_SUPPRESSED. Frozen1303files verified unchanged.
Raw log/JUnit:phase28i-wall-opening-coverage-fixed-red. First attempt had one
new-test collection NameError(missing pytest import),NOT a product RED;
phase28i-wall-opening-coverage-red retained. No production edits.
Independent saved-archive authoring baseline then PASS21source-plan contexts,
including11cropped contexts;10full material-region contexts. Raw current
log:phase28i-wall-opening-authoring-current. This is pre-pytest reader evidence,
not fresh producer/API/CI/native/Cloud acceptance. Authoring corrections:
canonical proof rows are ID-sorted(compare full identity maps,not list order);
non-plan schedules legitimately aggregate multiple opening/surface IDs(strict
identity conflicts apply to WALL/OPENING ink);partial adjacent walls need not
overlap an opening beyond their endpoint(no invented negative-length gap).
Every compared source field/instance remains retained,no geometry tolerance
or production readiness criterion reduced. New real-producer tests replace
the original three names;negative controls modify actual saved entities only.

First real cohort146PASS290.58s,0FAIL/ERROR/SKIP,exit0;independent146unique-case
audit and all21mutations PASS. Fresh archive f503bbc9d6cf10d6694ee742a7fed96cade3661201daaffb28290172ed3ce4ae,
saved-byte readback21face/21opening/10closed-region contexts PASS;1304file
source/dependency freeze cd4bf009e4545e9c4ad5a0bb27fed224d809b9874fa1f7d7088596aaf0927fce
verified unchanged through independent audit. Freeze ENDED before next edits.
Receipts:phase28i-wall-opening-current.{log,xml},current-cold.json.
Separately both OLD actual API downloads pass all3new readers(21/10/21 each),
phase28i-wall-opening-old-api-readback.log;not fresh API evidence.
Self-review strengthens wall status/opening Z/swing disclosure/declared WCS
bearing with4additional real-entity negatives. API reader serializes UUID
source dataclasses at the JSON boundary exactly as existing saved input;
the isolated API's original asdict floor_id is UUID,not a different source
identity. This caller typing correction is not a production/model defect.
New whole cohort and actual1P/3PAPI verification required after these edits.

### Genuine Final-Crop Context RED - 2026-11-15

Final cohort150PASS286.74s,0FAIL/ERROR/SKIP;independent150unique-case/25mutation
and saved-byte21/10/21view audits PASS. Actual fresh API then1PASS1FAIL260.04s,
not a release PASS. Source1304files SHA791b84198f88f0ce08985750470f07c077753d61aa20bd718f1dc16dbfa04e5e
verified unchanged through both runs. Logs:phase28i-wall-opening-{final,api-current}.
Final cold archive1f22d9078216c0aaa520cd18cc9aa423ece93360e9c3f75ce0478b0d50adc024.

The1P actual source exposes P-703 missing600mm of wall face x=4800,
y=5975..6575. Source wall centerline x=4875,thickness150;the actual parent
plan contains its face. Independent raw source/ink diagnostics:
phase28i-wall-opening-api-{first-readback,wall-root,crop-root}.log.
This is NOT a float-edge tolerance issue:source selection crop is
(1475,5975,4775,9375),final declared crop is approximately
(1500,5975,4800,9375),a25mm rightward move.

Root files/functions BEFORE production edits:
discipline_dxf_package.py::_wet_room_detail_source chooses physical context
against the provisional room crop. Later _normalize_text_for_scale calls
_wet_room_dimension_frame_bounds,which moves blank margins to retain actual
numeric ink. _build_discipline_document publishes the new final bounds but
never revisits source context. Consequently newly exposed continuous wall
ink can be absent despite unchanged source positions/widths/scale.
cad_truth_gate.py detail_wcs_coordinate_parity also filters relevance through
the ORIGINAL parent-room margin before comparing plotted walls,so it misses
this final-frame omission. Do not weaken the independent new visible-ink
assertion or change geometry/source numbers to conceal the missing edge.

Bounded root repair contract:after final numeric framing,before paper output,
add only previously unselected real wall/hatch context intersecting final
declared model crop,plus complete newly visible source joinery. Reuse normal
source projection/XDATA/units/bearing and final bay translation. Never import
arbitrary furniture/fixtures/pipes/notes or all distant floor geometry;do not
move/rescale existing source or widen the crop as a test workaround. Native
paper viewport padding is not extra source-detail scope. Strengthen runtime
truth relevance against final declared crop and actual viewport,not stale
initial margin. Retain focus-room/source-subdivision checks.
Pin the actual failed input bytes as one regression fixture,not a new backup
gallery. Reproduce the original missing600mm through the real generator before
repair;then both original/new source cases,all25corruption controls,related
mapper/truth tests and fresh1P/3PAPI must pass. Existing BatchB2FAIL,Ref80/full/
native/exact-SHA hosted/Cloud remain open;no blanket PASS or deploy.

Real failed-source replay reproduced1FAIL88.52s,exit1,exact same missing600mm;
source1305files f71c98b0731edfe215a936dec77553667fcfe1770fac4db1d3856939f0d302f9
verified unchanged through RED. Log/JUnit:phase28i-wet-final-context-red.
Only after this RED,add a bounded final-context completion pass that reuses
_project_group and imports newly intersecting source wall/hatch edges plus
complete source opening groups. It leaves distant context,fixtures,furniture,
pipes,annotations,numeric source,scale and final crop unchanged. Add a second
real-archive negative that deletes a newly exposed edge and requires the
runtime detail parity check itself to reject it;baseline must pass first.
The producer replay and runtime-reader negative share one actual producer
invocation from the pinned failed-input fixture,not stubbed CAD or fake data.

Second dependency execution1PASS1FAIL97.03s:actual failed-input producer now
passes all21/10/21source readers,but deliberately deleting a newly exposed
source wall still leaves runtime detail parity PASS. Exact RED is
ACTUAL_FINAL_FRAME_RUNTIME_MISSED_WALL_LOSS,not a generic checksum failure.
Log/JUnit:phase28i-wet-final-context-reader;1305source631a545d603099cd22fc26bb3cd621c1cc06fc0eb3b2b9659535e3bb22eeef17
verified unchanged. Only after this RED,repair runtime wall relevance to use
the finite final declared crop plus actual viewport intersection;legacy
contracts without final crop retain their original source-subdivision logic.
New final-frame metadata is fail-closed on missing/nonfinite/boolean bounds;
existing focused-room equality now uses that same final physical relevance,
so legitimate newly exposed source-owned walls are not falsely excluded.
Saved real producer bytes already pass independent readers and the runtime
single-edge deletion control after the reader repair;this is a cold diagnostic,
not the new pytest/full/API/Cloud acceptance. Ruff/mypy252 initially PASS;
whole related verification still required on final frozen source.

Whole related verification890unique cases TERMINAL887PASS3FAIL427.23s,
0ERROR/SKIP;source1305files9240cbcf7ac738547c42c96e8bd0512e54cfacaa8da6496d985e7bf17ca00292
verified unchanged. Both actual source archives/all25ink mutations/real runtime
edge-loss control/full truth module's120rotation/twist/subdivision/crop controls
pass. Three failures are all test_power_overview_grows_paper_instead_of_reducing_approved_scale:
its blanket assertion forces every non-power sheet to A3,including E-601.
The current electrical_sld contract was explicitly changed to A2/NTS for
readable source notes before this work. Immutable contract-file SHA256
5d7977601f50019ce7c902878b0ede69cceee52f6dfa11474bded403a9e443fc
is IDENTICAL in the old roundtrip freeze,the150case freeze,the890case freeze,
and current source. Thus these3pure contract-builder failures do not call or
depend on the new wet context code. Correct that exact stale SLD expectation
to explicit A2/NTS/fail_closed/twist0,not an arbitrary A2-or-A3 allowance;
retain ALL power overview/detail scale/paper/capacity/mutation assertions.
This test-only compatibility correction is not a source/scale concession.
Log/JUnit:phase28i-wet-final-context-final. Keep the3FAIL raw evidence;do not
relabel the old890run PASS. Whole current regression still required later.

Fresh API SLD acceptance also must call pinned PDF/A validation directly on
the same downloaded bytes,not rely only on a later manual cold script.
Existing API/hosted/required setup-verapdf wiring was verified before adding
that call. Save one compact bound receipt;no production Java dependency.
Initial policy-only retry3FAIL5.16s because the new test branch used the render
scope literal electrical_sld rather than the actual contract model_kind
electrical_single_line_diagram(cad_package_contract.py1001). Test authoring
error,not a new product RED. Correct the exact literal after source inspection;
the intended strict A2/NTS assertions did not execute in that attempt. API
was NOT started after that nonzero policy result. Source1305files verified
unchanged;retain phase28i-wet-final-context-sld-policy logs.

DI03 execution contract before edits:the historical round-trip function is
still a skipped unconditional assertion,not executable coverage. Add a guard
that fails on that exact missing requirement,then promote the original name
to actual producer/independent readback and real mutation controls. This is a
coverage RED,not an invented production geometry failure. Existing native API
ZIP diagnostic confirms the distinction:read/write preserves serialized CAD
records while ezdxf creates unpersisted INSERT SEQENDs and updates its own
writer timestamp. Compare every actually serialized handle/tag,all header
fields except explicit write-time/next-handle/version metadata,all classes,
layouts/block memberships and units. Only EZDXF_META/WRITTEN_BY_EZDXF value
is volatile;source/project/run XDATA and all geometry remain exact. Do not
weaken this to counts or selected primitives. Test LINE endpoints,ARC radius,
LWPOLYLINE bulge,HATCH scale,INSERT scale,DIMENSION definition,VIEWPORT scale,
layer weight,font style,XDATA,units,deletion,block member loss and added entity.
All native .dxf members,including standalone floors and discipline drawings,
must survive actual disk reopen. SCAFFOLD.dws is binary DWG,not ASCII DXF;
its existing native DWS gate remains separate,not an ignored DXF parser error.
Initial exploratory HeaderSection.items and utf8-DWS errors are invocation/
format-classification mistakes,not product RED. Preserve raw diagnostic logs.
Coverage guard baseline executed1FAIL1.47s,exit1 with exact error
CURRENT_DXF_ROUNDTRIP_SUPPRESSED;source1302files verified unchanged after
execution before promotion. Raw log/JUnit:phase28i-roundtrip-coverage-red.
First helper invocation hit TypeError comparing set to EntityDB.keys generator;
convert the keys to a set,not a product/schema failure. No producer changed.
First whole109case execution:107PASS2FAIL157.38s,0ERROR/skip,exit1. Positive
all6DXF disk round trips and12other actual mutations PASS. Two StopIteration
failures are negative-control target selection,not geometry loss:actual
captured-source A-ARCH has A-WALL LWPOLYLINEs and only paperspace INSERTs.
Its actual dxf/floor-1.dxf retains native A-WALL LINEs and101model INSERTs;
target that real file for all14mutations,keep exact expected rejection codes.
Do not insert synthetic lines/blocks or drop either mutation. The fresh API
saved-byte readback separately PASS6DXFs each for1P/3P. Raw initial109case
log/JUnit retained as phase28i-roundtrip-target-red;1303file freeze independently
verified unchanged before this test-only repair. No production change.

Deeper DI03 RCA BEFORE production change:repaired109cases PASS147.22s,exit0,
source1303verified unchanged,but that reader re-exported already-loaded
entities. Independent RAW tag comparison contradicts a complete raw-record
closure:ATTRIB group330owner changes on every fresh API drawing;the loader
repairs ownership before object re-export. Raw diagnostic:
scratch/phase28i-roundtrip-raw-record-diagnostic.jsonl (both1P/3P,all6DXFs).
Canonical root:DXFGenerator._draw_paper_space adds auto attributes without
rebinding children after creation. Installed ezdxf1.4.5 add_auto_attribs /
_new_compound_entity gives children the layout owner;link_entity/take_ownership
repairs them to INSERT later. Actual parent/child handles differ before/after;
the unrelated writer stamp exception cannot conceal owner fields.
Official ownership reference:https://ezdxf.readthedocs.io/en/stable/dxfinternals/handles.html
states INSERT owns its ATTRIB/SEQEND;the generic Autodesk entity330table is
not sufficient by itself to infer this compound-entity relationship.
Strengthen snapshot to RAW serialized tags,not TagCollector entity re-export.
Each corruption test must first prove an undamaged raw roundtrip baseline,
outside the expected-failure block,so preexisting owner damage cannot make
mutation controls falsely green. Capture actual producer RED before binding
ATTRIB and SEQEND owner to their INSERT in the shared paper-space renderer.
No source geometry,scale,text values/fonts/calculations or legacy bytes change.
109PASS is a narrower historical normalized-object proof,NOT DI03 closure.
Actual raw producer RED1FAIL1.57s,exit1:ATTRIB handle164 owner330='1B'
(layout) becomes'160'(INSERT) after read/write. Exact text/position unchanged.
Log/JUnit:phase28i-roundtrip-owner-red;1303file freeze verified unchanged
before fixing the shared titleblock's child-owner assignment. No core mock.
First raw111case retry95PASS16FAIL141.46s,exit1. ATTRIB repair holds;all
geometry controls correctly fail OUTSIDE expected-error blocks on the common
SEQEND owner baseline,so they cannot falsely count unrelated damage as PASS.
Diagnosis:logical hard ownership differs from SEQEND's valid serialized330
reference. Autodesk's common-entity330spec permits owning BLOCK_RECORD;
ezdxf1.4.5 link_seqend stores that layout owner,while take_ownership stores
the compound INSERT/POLYLINE handle. Actual reload changes only the active
paperspace SEQEND between these two real nodes. Do not force all SEQENDs to
INSERT or ignore330arbitrarily. Retain the factory SEQEND representation;
independent raw reader validates exactly ONE330and that it targets EITHER
its actual sequential parent OR that parent's actual layout,then compares
the same logical parent. Report BOTH raw aliases in readback. Attached ATTRIB
must still point to its actual INSERT,not any layout or arbitrary entity.
Add explicit unrelated STYLE-handle owner mutations for ATTRIB and SEQEND,
plus default/named paper layout positives. All other raw tags remain exact.
This narrows an over-strict new raw byte-equivalence assertion to validated
DXF reference equivalence,not a waiver of original geometry/source/scale gates.
References:https://help.autodesk.com/cloudhelp/2024/ENU/AutoCAD-DXF/files/GUID-3610039E-27D1-4E23-B6D3-7E60B22BB5BD.htm
and installed subentity.py::link_seqend/take_ownership;no unsupported owner
is normalized. Keep the111case raw failure log and source freeze.

Latest completed verification2026-11-15:114PASS146.57s (19actual CAD cases,
6catalog guards,89CI protocol/registration cases);0error/skip. Separate
actual1P/3PAPI2PASS269.54s and cold saved-byte audit PASS6DXFs percase,
PDF/A-2b,all32payload hashes/41sheet descriptors/18circuits/ports/values and
owned projects0. Current BatchB22rerun20PASS2FAIL59.73s on SAME frozen source.
Independent source/dependency/unique-inventory audits PASS;all jobs terminal
before checkpoint edits. Prior107/2and95/16logs remain historical failures,
not new skips. A cold receipt comparison initially mismatched Python tuple
aliases with their JSON list representation;normalize the comparison through
the same structured JSON encoding and retain ALL fields. This was a reader-
receipt typing error,not geometry loss;no saved bytes regenerated/altered.
Current cold receipts:phase28i-roundtrip-final-cold.json and
phase28i-roundtrip-api-cold.json;full raw log/stderr retained separately.
DI03LOCAL/API-only PASS;no native/Cloud/full/Ref80 acceptance inferred.
Next DI04-DI06 reader must join cad_sheet_id/source_layer/floor_scope rather
than assume a bare layer name:A-ARCH plan walls are A-WALL-F1/F2 LINEs;
bare A-WALL LWPOLYLINEs belong to elevations. Standalone floors retain
A-WALL LINEs. Architecture INSERTs are paper titleblocks,not missing model
symbols. Read actual inventory before selecting mutation targets.
Attempt to prune ONLY old owned roundtrip-current/owner-current scratch
outputs was rejected by execution policy despite checked absolute targets
and reparse-point containment. No cleanup occurred and no bypass was tried;
current final/API artifacts and old raw logs remain. This is not a test,
CAD or Cloud failure,but do not claim storage cleanup completed.

1. Resolve the two full source-contract positive cases with real complete
   source obligations;the incomplete UNIT fixture is not engineer acceptance.
2. Promote DI04-DI06 independently on actual generated bytes,with targeted
   deleted/changed geometry controls;keep all legacy requirements visible.
3. Run current whole registered regression,then native/exact-SHA hosted and
   deployed Cloud/browser/download proof. A local data reader is not live UI.

## Authority And Scope

Goal ACTIVE; canonical D:/Linux_Work/SCAFFOLD_canvas_detail. Self-review only.
Read AGENTS, active28I plan/Goal, current review packet, CAD skill/routing,
CAD Quality Gate section12 and refreshed25row local matrix. Previous turn is
verified progress:related587PASS/API5+CAD-SLD2/cold consumers;not full/Cloud.
All original source/Ref80/physical-scale/readability/current native/exact-SHA
hosted/deployed Cloud gates remain. Business redesign/pricing and human CAD
editing remain deferred;this work tests persisted values/format integrity,
not current price validity or physical engineering approval.

## Root Findings Before Code

1. tests/semantic/test_future_document_quality.py still contains6 skipped
   assertion-only placeholders. This is missing coverage,not6 proved product
   defects. test_v1_1_catalog_guard.py::test_v1_1_no_unguarded_future_skips_for_current_requirements
   explicitly requires skip reasons for two of them,so honest promotion would
   fail that stale oracle. Replace the competing policy only after actual
   functional tests exist;never delete required test names/coverage silently.
2. services/generators/boq_generator.py::BOQGenerator.generate already writes
   ROUND(Quantity*UnitPrice,2),SUM totals,units,source trace and cached results.
   _with_cached_formula_results preserves formulas. Coverage must independently
   compare all persisted rows/units/Decimal totals/formulas/caches. Cached
   agreement is NOT native Excel recalculation or approval of source prices.
3. services/generators/dxf_generator.py::DXFGenerator.generate writes selected
   floor/discipline/proof/support hashes,but final manifest v2 lacks one exact
   payload inventory. Assumptions PDF/trace/late proofs can be outside those
   checksum groups. Final bundle is assembled around lines3204-3322;inventory
   must bind FINAL bytes,including the generated cross-artifact verdict.
4. services/generators/cad_quality.py::verify_dxf_zip_quality builds a dict
   from ZIP names before checking duplicate entries. Schema comparison uses
   lexical >=v2,not an explicit supported-version contract. New manifest v3
   must require complete SHA256/byte counts and reject duplicates/unsafe paths/
   unknown schema/missing or extra inventory. Keep v2 legacy readback explicit,
   not relabeled as full new inventory proof. Manifest cannot hash itself;
   disclose exactly that exclusion and retain outer export/download SHA binding.
5. CAD four historical placeholders still need independent actual-output
   promotion:all-document round trip,two wall faces,closed source wall envelope,
   opening identity/host/coordinates/XDATA. Current contributor draws editable
   native LINE/ARC symbols,not INSERT blocks;Composition v2 requires source
   symbols/lineage,not a particular container. Do not claim INSERT capability.
   Exterior centerlines are not themselves a closed boundary:room-owned walls
   and intentional openings/landings must be evaluated as source wall regions,
   not replaced by a bbox or an invented wall around a stair landing.

## Acceptance And Ordered Tasks

| ID | Required proof | Status |
|---|---|---|
|DI01|All5actual BOQ producers:every row/unit/quantity/price/formula/cache/total/lineage against immutable real API source;real corruption controls must fail|LOCAL producer/readback PASS;API/Cloud OPEN|
|DI02|Actual new CAD ZIP v3:exact every-payload SHA256+bytes,only explicit manifest self-exclusion;consumer rejects missing/extra/changed entries,duplicate/unsafe paths and unknown versions|LOCAL producer/backend/frontend controls and fresh1P/3PAPI+cold PASS;Cloud OPEN|
|DI03|Every actual DXF reopens/writes/reopens without geometry/layer/unit/XDATA/viewport loss;changed geometry rejected|LOCAL raw producer/16mutations/default+named paper and fresh1P/3PAPI+cold PASS;native/Cloud OPEN|
|DI04|Both visible wall faces and opening gaps match source thickness/intervals,all instances;deleted face rejected|LOCAL two actual producer sources/25ink negatives and fresh1P/3PAPI+cold21views each PASS;native/Cloud OPEN|
|DI05|Actual wall-region envelope closes and matches canonical source regions,without hiding intentional apertures or inventing source;deleted exterior part rejected|LOCAL10full material-region views per source/API PASS;native/Cloud OPEN|
|DI06|Every opening retains identity/host/room and actual placement/type-specific symbol geometry;wrong IDs/coordinates rejected|LOCAL21views/source IDs/host/room/geometry/XDATA plus fresh1P/3PAPI+cold PASS;native/Cloud OPEN|

DI01-DI02 lead this dependency repair;DI03-DI06 remain explicit Goal tasks,
not waived/deferred or accepted because other modules pass. Capture real RED
of missing coverage separately from product RED. Product archive repair starts
only after a generated-output RED and source/consumer RCA above. Promote tests
into real CAD/semantic/required CI selection;do not force skipped placeholders.
Keep all surrounding tests and legacy reads,then actual API/native/Cloud proof.

Refreshed local audit is FAIL/exit1 due to absent elevation/roof/site source in
its deliberately incomplete declared probe;truth reader PASS. This is neither
a new real-API failure nor full CAD acceptance.25row matrix lives in
scratch/cad-quality-current-state/cad_quality_current_state_audit.md.
No push/deploy or completion claim. Current executable evidence follows here.

Initial DI02 invocations are NOT product RED:17connection setup errors came
from omitted explicit local DATABASE_URL while55439was listening;then17setup
errors correctly enforced missing export_id. The immutable actual capture was
taken before export creation. Replay now owns a fresh export UUID only;all
engineering/source values and raw capture bytes remain unchanged. Product
code remains untouched until the actual archive assertions execute and fail.

Actual DI02 RED now TERMINAL17FAIL231.67s,0ERROR/skip,exit1. Fixture generated
the real complete CAD archive;raw log/JUnit:phase28i-archive-integrity-red.
New producer still emitsv2;consumer has no complete-payload check and lexical
schema comparison labels /999valid. Some overall quality reports already FAIL
other source obligations;do NOT claim every corrupted archive was accepted by
all gates. These17failures prove missing DI02-specific producer/consumer proof.
Exact1298source/dependency freeze verified unchanged after run. Next source
repair:final assembly v3 and strict complete inventory;no CAD/engineering changes.

Dependency discovered before frontend repair:DocumentPreviewModal.tsx::
readDxfZipPreview accepts manifestv2 only and cad_package_contract/1 only,
including readProof. Actual current API ZIP already declares package_contract/2.
Thus this is an existing consumer mismatch as well as a prerequisite for v3.
Expose the existing pure reader for direct real-byte acceptance (no behavior
change),then capture its actual RED on saved real API bytes before changing
version/inventory logic. Use actual installed Vite/fflate/WebCrypto,no mocked
API/crypto/CAD bodies;this is a data-consumer proof,NOT browser or Cloud.
Required integration/CDbackend also need the same real frontend test dependencies
as hosted API canary;existing workbook consumer already shares that dependency.
REPO_FOCUS.md named by the installed frontend skill is absent in this checkout;
current AGENTS/active user Goal remains the authority,not an invented freeze.

Actual frontend consumer RED on SAME saved real API v2ZIP:exit1,
Unsupported cad_package_contract schema;phase28i-archive-frontend-red.log.
Only exporting its existing pure reader preceded this RED,no version/hash
behavior change. Frontend now supports package contracts1/2 and manifests2/3,
verifies every v3payload via real WebCrypto,and rejects duplicate/unsafe ZIP
names before fflate collapses them. Legacy v2 is explicitly partial coverage.
Real Node/Vite probe is not a mock or browser/Cloud claim. Add that reader to
actual1P/3PAPI test and source-bound producer/corruption controls.

Policy/dependency baseline:11actual BOQ/formula/cache/unit/corruption cases
PASS4.26s;3FAIL are stale skip-requiring guard and two missing lane inventories.
Separate dependency baseline5FAIL21.84s:4missing/conditional real frontend
installs plus old schema-v2-only producer oracle. Fix all4test jobs and require
the stronger v3inventory in the producer oracle,retain deliberate v2 legacy
controls. Raw logs/JUnit:phase28i-integrity-policy-red and
phase28i-archive-dependency-red. No suppressed failures or core mocks.

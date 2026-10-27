# Phase28I Exact-SHA Hosted CI RCA

## Scope And Evidence

Feature-branch validation SHA864a96eb61acff4588725ad23b6108dc9c199679.
Manual GitHub-hosted CAD canary40386417234;PR CI Required40386413030.
Both are completed FAILURE;trigger-cd skipped.No production deploy.
Manual CAD receipt audit:scratch/phase28i-hosted-864a96e-receipt-audit.json.
All1366 unique CAD nodes assigned/executed:1355PASS/11FAIL,0skip/xfail.
Four real Brief/DB/Generate/Download scenarios PASS on separate ephemeral
hosted PostgreSQL services;this is not deployed Cloud Run,UI or native proof.
Source/dependency/run identity agrees across all12hosted receipts.
Full terminal logs and compact receipts retained under scratch;Actions CAD
artifacts are about300KiB total,not a full successful CAD/PDF upload.

## RCA H1: Wet-Room Frame Capacity

Nine distinct existing SLD/site/house/rotated CAD cases fail during full real
DXF generation, before their own final assertions.P-701 protected framing ends
around4600x4068mm on hosted,4600x4069mm in reproduced local real scenario.
1:25 requested,allowed only25;paper available308x170mm and fit padding1.05.
4068/170*1.05=25.126,so the protected frame exceeds the required margin even
though raw ink fits the viewport. Existing fixture test local reproduction:
scratch/phase28i-local-hosted-p701-red-20261027.log/xml,1FAIL22.04s,exit1.
Failure is not solely Linux font variation and is NOT a router time budget.
Owners:_normalize_text_for_scale -> _wet_room_dimension_frame_bounds ->
_select_viewport_solution (discipline_dxf_package.py).The frame helper retains
the larger prior context crop even where blank margins may be unnecessary.
Whether source-owned objects or real dimensions actually allow a smaller frame
is a HYPOTHESIS until the actual failed entities and crop are captured.

Actual failure captured after exception,without tracing or replacing core logic:
scratch/phase28i-hosted-wet-regression-capture-20261027/;source SHA256
bdb7153a74c8b965dbfe9c95269ee574b8a61838c243086e73e5d1c649d59231,
DXF SHA256 a19bcc8f9a6c75e1b8b63bc4f5c3091fde0802ad692bfea0e70c726a4e024de3.
Source room3400x3600mm,dimensions3400/3600mm;protected dimension extents
(-387.610,-31.250,3431.250,3987.610).1mm paper guard adds25mm each side.
The room and dimension ink themselves need4068.86mm vertically including
clearance;A3 at1:25 with fixed5% padding permits4047.62mm. This is not merely
blank context that can be trimmed.The actual north arrow extends to4003.408mm;
cropping it to force A3 would silently lose a required orientation symbol.

2026-10-27 human permits larger paper and simple correct reference-aligned
patterns without further questions.General source-contract fix proposal:
retain both A3 width choices first;when source room/crop cannot fit either at
true1:25,try standard A2 full-room policy before fixture coordination zoning.
Retain A3 for rooms it supports and existing A3 zoning when full room cannot
fit A2.Do not select by sheet/project ID or change1:25,source,fonts,rails,
1.05 fit padding or dimensions.A2 plot media/viewport and source IDs must be
verified in delivered/native output;local contract alone is not acceptance.

Contract RED1FAIL became10targetedPASS.The original SLD generation failure
also became1PASS34.99s after the general A2 contract change,not full regression.
An additional full-DXF readback test verified owned dimensions/physical1:25,
then failed its new north check because it searched MODEL_SPACE only.Actual
delivered DXF independently shows four P-701 north entities in PAPER_SPACE:
one stem,two arrowheads and an N label with north_vector=0,1 and upward stem.
The initial north test was incorrect,not proof of missing ink.Revise its oracle
to assert all four actual paper entities,orientation and existing clip checks;
do not drop the north requirement or weaken source/scale checks.

After A2 full-package creation,independent verify_cad_package_truth returned
FAIL for P-701 plot contract:expected paper was None.The actual saved layout
reports SCAFFOLD-MONO.ctb,AutoCAD PDF (High Quality Print).pc3,standard A2
594x420mm,correct media and plot flags.Root owner expected_sheet_paper_contract
permits A2 only for linked1:100 power overviews,not the newly human-authorized
full wet-room1:25 detail.Frozen failed package SHA256
901383e5ef4bf4be0a8a0e374535e89fea35413ea75da4c02df64a834b348143.
Add real-package RED and media/source/scale/crop/scope mutation controls,then
extend that reader contract only for source-owned full-room1:25 A2 details.
Continue rejecting A2 unrelated sheets,wrong media,size,source or scale;do not
skip plot-style checks or mark the failing ZIP as an earlier API export.
The real A2 package produced2RED/9negative-control PASS,then21selected reader
controls PASS after a scoped contract update,including existing power A2
controls and manifest-summary form.Full package truth now PASS on the same
recorded bytes;this does not prove native plotting.

The independent native harness Get-ExpectedNativePlotMedia has its own
power-only A2 rule and therefore still rejects the same actual P-701 manifest.
Add a real manifest-driven PowerShell RED before updating that reader;prove
wrong source/crop/scale/format and existing power overview controls remain RED.
Only then run actual AutoCAD roundtrip/plot with the real A2 package;reader
contract acceptance alone is not native physical-scale proof.

Native reader RED: `scratch/phase28i-native-wet-media-red-20261027.log`
records `Unapproved A2 native sheet contract` against the actual frozen
manifest. The reader now admits only source-owned full-room A2 1:25 with the
existing exact scale and fallback policy. Real manifest plus seven negative
mutations PASS, preserving linked-power A2 and small-room A3. The new test is
included in the hosted shard suite; no hosted result is claimed yet.
The current unit file completed 18 PASS in 56.71s, including actual full DXF
generation, truth and measured room dimensions.

Actual AutoCAD 2026 local source replay successfully opened, audited, saved,
reopened and plotted 30 sheets: A8/E12/P10. Its source ZIP remains the frozen
regression package above, NOT API, cloud or user acceptance. Independent native
inspection `scratch/phase28i-wet-a2-native-inspection-20261027.json` is FAIL:
E-201-Z02 clipped grid and insufficient independent wall axes, P-201 paper
callout collision (`Kitchen sink / L01-FD-01`), and P-211 insufficient wall
axes. P-701 rendered score 100 in this automated gate, not proof of full Ref80
or acceptance of other sheets. Scale-bar checks for E-201-Z02 passed but do not
substitute for the failed independent wall-axis check. Image inspection of
P-201 also shows densely packed annotations; preserve this FAIL for RCA.
P-201 root: `_draw_sanitary_paper_callouts` reserves nominal 9.5 mm row
pitch, then moves each reference line downward after measuring plotted text to
preserve its 0.5 mm internal gap. The corrected two-line block is about
7.669 mm high, leaving only 1.831 mm between blocks instead of the required
2 mm. Exact generated geometry: `Kitchen sink` upper bound 136.5039226 mm;
`L01-FD-01` lower bound 138.3344763 mm. Added assertion on regenerated real
package; `scratch/phase28i-p201-native-clearance-red-20261027.log` is 1 FAIL
with these exact labels. Compute a conservative pitch from the same font's
measured name/reference ink heights plus both clearances before allocation;
do not relax the collision gate, hide labels or move source fixtures.
After reserving the measured two-line font envelope before allocation, the
complete 18-test wet-room file PASS (44.51s), including the former RED. This
is local source replay, not yet a new native or hosted verdict. The existing
oversized sanitary zone regression also PASS (22.73s).
Visual inspection of the earlier native E-201-Z02 PNG additionally shows the
air-conditioning label intersecting/obscuring the north marker. Its exact
label/arrow ownership and clearance need a real-output RED and root fix;
automated score and successful plotting do not approve this image.
Fresh regenerated post-fix package was independently opened/saved/reopened and
plotted in AutoCAD: A8/E12/P10. Its independent inspection remains FAIL, but
P-201 is no longer in the drafting errors. Remaining: E-201-Z02 clipped grid,
E-201-Z02 and P-211 insufficient wall-axis scale constraints. Receipt:
`scratch/phase28i-p201-clearance-native-inspection-20261027.json`. Source is
local regression replay, not API/cloud. E-201-Z02 measured C-10 label bounds
(256.5605,249.8338,293.3688,253.6667) intersect north stem at x=292. The
north marker was projected before allocation, but routing ink records only its
text, not the arrow lines; static text-domain obstacles thus miss this ink.
Real full-regeneration RED `scratch/phase28i-north-label-red-20261027.log`:
E-201-Z02 C-10 intersects north stem and both arrow heads. Reserve the complete
paper-space marker as one bounded obstacle for label allocation and leader
routing; retain source north vector, physical scale, source device and labels.
After reserving actual paper-space arrow ink, the full actual-output wet file
passes 18 tests, including all electrical sheets' marker/label collision check.
Full sanitary layout regression: 291 PASS on isolated local PostgreSQL. An
initial run without its test DB URL produced connection-refused setup errors;
that infrastructure error was retained and not counted as an engineering RED.
The explicit 0/90 rotation and four-side joint-leader control passes 8 tests
after updating its independent font-bound pitch expectation. Native replay of
the north fix is pending; hosted results are still from the older 864a96e SHA.
Subsequent native replay of that fix visually separates C-10 and north; the
independent overall native verdict remains FAIL on grid and wall-axis checks.
An actual full-generation RED `scratch/phase28i-plan-zone-grid-red-20261027.log`
identifies E-201-Z02 grid fragment (5000,13455.4)-(5000,16750), entirely
outside its actual cropped viewport. `_gap_grid_lines_around_room_labels`
splits a source-selected long grid and appends every resulting segment, even
segments entirely outside the zone. Keep every visible fragment and original
grid lineage; omit only derived fragments wholly outside the actual viewport.
Do not mark the clipped grid as intentional or disable the rendered gate.
After pruning only derived grid-gap fragments outside the actual viewport,
26 wet/north/grid tests PASS, including 0/90-degree controls for visible versus
invisible split and untouched original grid. Sanitary regression 291 PASS.
Fresh local AutoCAD replay of actual regenerated package opened, saved,
reopened and plotted A8/E12/P10. Independent rendered drafting errors are now
empty for all 30 sheets; overall verdict remains FAIL because E-201-Z02 and
P-211 each have only parallel wall faces and no independently measured
transverse axis meeting the existing scale gate. Receipt:
`scratch/phase28i-grid-clearance-native-inspection-20261027.json`. No Ref80,
Cloud, deployment, model-truth or full quality PASS is implied by this result.
Independent exploratory grid measurement (`scratch/diagnose_native_grid_scale.py`,
`scratch/phase28i-native-grid-diagnostic-20261027.log`) does NOT pass: both
source grids use CENTER dash-dot patterns, unsupported by the native simple-dash
metrology. P-211 has real horizontal and vertical grid axes, but they cannot be
used as a scale proof until the full source-resolved dash-dot pattern, clipping,
mutated axes and native PDF strokes have their own passing controls. The
diagnostic is not a gate and does not waive the two existing wall-axis failures.
Further local diagnostic `scratch/phase28i-center-pattern-diagnostic-20261027.log`
found actual dash-dot strokes in both source axes but also coincident grid-bubble
ink and viewport-edge partial dashes. A trustworthy extension must distinguish
those strokes and test the original source phase and clipped endpoints; fitting
or ignoring unexpected ink would not prove physical scale. No production scale
gate has been changed as a result of this experiment.

H1 acceptance:derive eligible frame extents from actual physical room/doors/
windows/fixtures/dimensions,including fixed paper clearance and existing1.05
fit policy,then retain complete owned ink and measured values at1:25.
Crop blank neighboring context only if proved safe;do not enlarge scale,
decrease text,hide dimension/source or exempt the final rendered gate.
Actual over-capacity owned geometry must still fail,not be cropped or faked.
Verify 0/90 twists,physical scale,exact owned instance/measurements/clearance,
dimension-source XDATA,existing wrong-crop controls and actual delivered bytes.

## RCA H2: Horizontal Rail Float Boundary

Two real hosted tests fail top/bottom with mathematically equal reservation
reported as29.671801741460143 versus29.671801741460147,approximately one ULP.
Geometry/source placement owner:layout_sanitary_paper_callouts in
sanitary_annotation_layout.py. Root arithmetic and available rail handling
must be measured;do not replace the geometric invariant with a tolerance.
Add regression using the actual hosted measured width, verify both rail sides,
full width+8mm reservation,stable ordering and no leader/label/source changes.
Real Linux width21.671801741460147 replayed through the same existing unit
fixture on Windows:2FAIL/2PASS,exit1;both actual rail sides reproduce the
exact hosted subtraction.Main owner is reflow_horizontal:forward/backward
centre arithmetic rounds the separation one representable value inward.
Fix rounding toward an actual valid position within paper and text domains;
do not add tolerance,shift source anchors or silently accept a smaller gap.

## Other Independent REDs

Required CI 40418588155 on 239c520 completed FAILURE; trigger-cd skipped.
Document semantic job 121907296100: 56 FAIL / 1427 PASS / 7 SKIP in 654.60s.
Full failed-job log: `scratch/phase28i-hosted-document-semantic-239c520.log`.
Repeated actual CAD exports fail E-101 missing/ambiguous RCP detail coverage;
PUMP-CALC refuses needs_data source, roof notes need continuation, PDF E3 still
has A3-only test expectation, LOAD-SCHEDULE header test reads presentation
metadata, and engineer/contractor ZIPs lack required exports after failed
generation. These are separate hypotheses, NOT waived or assumed stale tests.
Existing skipped tests do not satisfy the no-skip completion requirement.
Backend/integration jobs cancelled are not PASS. Prior 1389 CAD and four API
passes therefore do not prove the wider real export matrix. Reproduce CAD RCP
coverage with exact semantic source after native axis proof; do not weaken the
source-coverage assertion or count a representative canary as full acceptance.

New exact-SHA hosted CAD canary run 40417036377, revision
1377e7d8709ec8eb93b2b760af0b89b1fc136fdb: compact audit confirms 1,386/1,386
CAD tests across 8 shards and 4/4 real isolated PostgreSQL API cases executed
successfully. Frontend canary PASS. Overall canary FAIL: backend golden 204
PASS / 2 FAIL, because post-deploy live workflow still omits report-source and
all-PDF browser gates. Each browser test registers a user and creates a project;
its current scope is explicitly local and its project archive is not user hard
purge. Wire only after exact-owned Cloud account/project cleanup, honest scope,
timeout and evidence transport are proven. Do not fake commands or lower the
golden assertions. This canary is not deployed live/cloud/native proof.

- Canary frontend and PR lint fail Prettier on documentsCatalog.ts and its
  siteFootprint test.Local identical Prettier check also exits1. Format only;
  no UI behavior/values change.
- Canary golden:203PASS/3FAIL. NativeCadPublisher.cs existed locally but was
  omitted from scoped commit; correct the general source dependency inventory.
  Other two guards correctly detect missing report-source/all-PDF post-deploy
  browser steps. Do not delete/skip/relax them; inspect actual user-path suites,
  identity/cleanup and required environment before wiring.
- PR backend mypy:442 errors in50 files;139 arg-type,76 assignment,59 union-attr,
  50 attr-defined,39 var-annotated. Treat as actual CI RED,triage root causes
  and real possible defects;do not use broad ignore/exclusions or test masking.
- Local mypy 2.3 full run reports 440 errors, not the CI mypy 2.4 count. In
  `drawing_conventions.floor_plan_visual_bounds`, four local mypy errors occur
  because the aggregate numeric validation does not narrow the optional tuple
  entries before comparison/arithmetic. Split validation and typed narrowing
  after the same finite/boolean checks; preserve source numbers and all invalid
  input rejections. Verify existing stair/visual tests and exact focused mypy.
- `stair_section_proof.check_stair_section_ink` has three mypy REDs: source
  section endpoints are always two coordinates but a generator creates a
  variadic tuple type; the face-to-segment dictionary needs its actual element
  type. Spell out the same coordinates and types, retaining every geometry,
  source-owner and plotted-ink assertion; rerun stair section controls.
- PR backend/integration/document gates were cancelled after failed jobs;not
  PASS and not evidence that the whole test suite ran. Frontend tests,
  migrations/build/actionlint and live-regression jobs completed successfully;
  do not infer unrun native or deployed live checks from those results.

## Acceptance And Follow-Up

First capture the exact real regression failure frame after exception without
tracing core runtime,then add focused RED for actual protected content/capacity.
Apply fixes one dependency at a time only after its own RCA/RED;rerun upstream
controls before whole local/hosted suite. Persist full source/coordinates,never
test an invented geometry snapshot as an actual Cloud export. Keep Goal ACTIVE.

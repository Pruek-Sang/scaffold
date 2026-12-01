# Phase28I Site-Bounded Source Layout / RCA Before Repair

## Current Verified Checkpoint - 2026-10-20

Source repair/profiles are implemented, but full Goal/release remains FAIL/ACTIVE.
177unit PASS; original10PASS3FAIL; compatibility98PASS1FAIL. Corrected actual
API8PASS1FAIL72.85s, no errors/skips. Exact9API rerun initially hit stopped local
PostgreSQL and produced9connectionERROR; checked no process/listener, inspected
owned postmaster.opts and restarted the same cluster at127.0.0.1:55439. Identity
verified by actual SQL. No Neon/Supabase/Cloud operation. No hiding infra errors.

Final source manifests1042files: full cohort3dee275375e74448a6dbf6ac41bd50b33bcd0cb9d1ad4e8ad451c643ee7c8e41;
correctedAPI0bdffab3cc924ebd0d9ebbc65f47a4893c7e359c0dfbc843e3e41ce486921949.
Only named-argument test correction differs; all producers/dependencies identical.
Independent scratch/report-compact-source-verified-20261020/receipt.json records
4actual source checks, exact11room/calculator dimension parity, actual1:50 PDF
setback paths/labels (max paper error0.00002043mm), previous actual wrong4m PDF
rejected by line positions, source coverage precision and25floor-aware XY pipe
paths,88recorded owned project IDs absent. Integrity exit0 is NOT release PASS.
Both positive55sqwah and original50sqwah compact actual PDFs visually inspected;
remaining X3 small text/compass/titleblock/partial-surface gaps are NOT waived.
New original compact PDF proves53m2 ground room coverage, not full building/slab.
No push/deploy/native/live/Actions upload. Metadata/index edits follow tests.

Next: E-101 measurement orientation/ink RED+repair; E-201-Z03 continuation;
deterministic protected-room reservation RED+repair; explicit infeasible-program
contract/rollback. No further shrinking merely to satisfy an impossible test.
Complete business docs/price/formula/quantity/Ref80/full-suite/exact-SHA CI/Cloud/
native/live still required. Human editing DEFERRED, not PASS.

Goal ACTIVE; previous source-coverage turn was PROGRESS, not full acceptance.
Canonical worktree SCAFFOLD_canvas_detail; no external reviewers/subagents.
Read Goal/AGENTS/current28I plan, site/footprint packets, BIM source routing,
layout/materializer/roof/adapters, graph context and live acceptance contract.

## Root Cause / Dependency Map

1. materialize_brief_to_rooms calls generate_layout without a sourced width,
   hard_bounds_m or site origin. Default10m soft target starts at0,0 despite
   _site_design_intent records the compiled front/rear/side inputs separately.
   Its no-leaf fallback side1.5m is NOT this actual Brief's compiled side2m.
2. generate_layout deliberately extends soft widths and pushes rooms upwards
   around stair reservations. This is acceptable for an unbounded preliminary
   sketch, not a site-bounded source producer. It already supports hard bounds,
   but its fixed wet-lane heuristic can reject feasible arrangements. For real
   placement retain exact room dimensions, fixed stairs and side intent; never
   shrink/rotate rooms or clamp setbacks to fit.
3. Room boundaries represent wall centrelines (layout_engine comment); source
   walls use0.15m thickness in _upsert_rectangular_room_geometry. Whole wall
   faces, not just room vertices, must respect the declared site envelope.
4. _plan_brief_stairs defaults its geometry origin to0,0. Default-generated
   stairs and rooms need one shared sourced origin. Explicit stair origins are
   WCS and must not be silently translated. Protected geometry must be checked,
   not overwritten or left invalid by a successful revision.
5. _ensure_roof derives an envelope from these out-of-site walls and adds the
   source overhang. Correct source placement and validate actual solved roof
   boundaries, never shift eaves/resize the lot in a renderer.
6. The old test named feasible_setback only proved that explicit7m was retained;
   it never proved room/stair packing. Actual10m lot/compiled side2m gives5.85m
   inner width. Ground living/parking/dining/kitchen all have widths>=3m, so
   no two can overlap in Y on width5.85m; their lengths sum17.5m>14.85m even
   before bathroom/utility/stair requirements. The original50sqwah profile is
   genuinely infeasible. Calling it physically feasible was wrong. Preserve
   source inputs and reject with
   source-rich clarification/rollback, not silently reduce the setback.

### Actual API Correction / No Baseline Substitution

Pre-repair source unit6FAIL1PASS and original API3assertion FAIL14.51s prove
the prior defects. First post-repair API13FAIL25.74s: ordinary original50sqwah
Brief now receives422 because actual compiled side2m leaves5.85x14.85m, not
the6.85m assumed by the initial portable fixture/positive API expectation.
That positive expectation assumed the wrong source; never change2m to1.5m to
turn it green. The generated-file journey is now BLOCKED/RED for this original
input, not an accepted compatibility PASS. The original36row50sqwah scenario
remains OPEN and its existing tests/raw13FAIL stay intact.

Add a separate actual55sqwah11x20m positive input: compiled side2m yields
6.85x14.85m, matching the feasible unit program. Keep original50sqwah as a
typed clarification/9-table rollback control. On the positive55sqwah case,
front7m leaves6.85x10.85=74.3225m2<75.476m2 known rooms+shaft, so reject7m
unchanged. This is not permission to enlarge the user's land or shrink rooms.
User subsequently approved explicit automatic compact preliminary profiles.
Apply CP1-CP6 in the current28I plan: original profile first, only proven
infeasibility permits a finite versioned default-only fallback. Never alter
explicit/protected sizes, land, setbacks, parking or stairs. Disclose selected
dimensions/rules and recompute downstream from the actual source, not drawings.
This approval supersedes the previous original50 clarification expectation only
for unspecified preliminary dimensions; locked impossible input still rejects.

### Final Pre-Profile Evidence

First compact-only original regression:9PASS4FAIL58.90s, original tests unchanged.
One-floor2bedroom program and7m-front revision need a narrower preliminary
archetype; no rectangle may be resized continuously to force a fit. Add finite
residential_compact_narrow_v1 (living2.8x4m, bedroom2.8x3.5m, other compact
dimensions unchanged), only after original and compact_v1 both prove infeasible.
These are declared product design assumptions, not legal/clear-width minima.
Two prospective pure layout cases FAIL before adding this profile;6controlsPASS.
The original2floor baseline still selects less-compact compact_v1.

CP4 snapshot RED:actual Run succeeds but input_snapshot has no source_assumptions.
design_runs.execute_design_run only saves runtime_spec.assumptions() field names,
not the source Assumption rows generated by materialization. Freeze sorted actual
spec-owned assumption records in the immutable Run, preserving IDs/status/text;
exports already receive input_snapshot as GeneratorInput.spec_json. This is
lineage transport, not yet proof all PDF/XLSX/BOQ surfaces display disclosure.
Prospective actual API1FAIL9.21s precedes snapshot repair.

The proposed7m-front narrow positive predicate was NOT proven feasible. After
adding the finite narrow archetype the1floor case passes, but2floor7m remains
proven infeasible. Correct only the NEW predicate to a finite-profile rejection
control; preserve the old original13scenario test, including its unsupported
feasible_setback expectation, as visible RED. Do not keep shrinking until green.
The two new site-layout rollback controls now explicitly lock original dimensions
before testing rejection; their earlier default-only422 expectation is superseded
by the user's compact-profile permission. This is a declared contract change,
not weakening a room/setback/scale check. Original13scenario tests stay unchanged.

### E-101 Fixed-Ink Owner Confirmed, Not Yet Repaired

Unpatched exporter replay report-compact-e101-owner-20261019 captures actual
model/paper TEXT owners from exception frames, without replacing core functions.
SourceSHA eeced96465f5cfaf322d8d7d4a49f1f3f2f1f0d46372b16e79b14f1e7f5f2829;
contextSHA c2fc33c534e45e56f742f90b05e5afc37dfbd7a75c18423f13dc4d2c931b0113.
The containing box belongs to model TEXT handle1EF, A-DIMS-F1-RCP, `14.50 m`,
RCP_DIMENSION, width6000/depth14500mm. Its paper box is
(180.15903623000446,189.42096675940698,192.77840867202357,192.61503224371802),
containing switch anchor(189.95005578434734,189.96703224371805).
Root function dxf_architectural_views._add_measurement_annotation always draws
horizontal CENTER text with global+Y offset, including vertical dimension lines.
The left dimension's horizontal text extends into the plan and covers the source
switch anchor. Callers include RCP and other architectural measurements. Add
translation/orientation/ink RED before repairing this generic text placement;
retain measurement endpoints/value, actual scale/text height, source devices and
static collision gates. No extra routing budget or obstacle suppression.
Measured4326expansions at3.8M/64s caps, local exportFAIL31.907s; no CAD ZIP or
native/live acceptance. The fixed-ink owner is no longer UNKNOWN in this replay.

### Actual X3 Inspection Finds Another Source-Number Defect - 2026-10-20

Rendered actual PDF in report-compact-profile-verified-20261019 visibly says
Initially misread the reduced image as Front6m/Rear4m. Actual PDF text extraction
and serialized GeneratorInput prove4m on ALL sides, while source rules are
front3m/rear2m/sides2m. Use the exact text/JSON, not the image misreading.
The source/PDF footprint oracle does NOT validate setback labels/lines; its PASS
must not be extended to whole X3. geometry_loader.load_geometry_from_db hardcodes
SetbackRules(), ignoring SiteBoundaryVertex.properties.setback_rules. The dict
parser likewise reads only project.properties, not persisted boundary properties.
Add actual downloaded PDF numeric assertions before CAD generation and prospective
parser/source consistency tests before repair. Bind both snapshot/directDB paths
to one parser; reject contradictory declared values, preserve raw numeric values,
and do not move source rooms/setbacks or enlarge tolerance to match wrong PDF.
Actual export uses _geometry_payload_from_loaded_rows -> load_geometry; its
legacy site.* read sees no nested site in RuntimeHouseSpec and emits an empty
project.properties.setback_rules. The parser ignores populated boundary source
rules and defaults all4m. DirectDB separately also ignores boundary rules; both
need the same source parser. Prospective real PDF1FAIL10.66s and unit8FAIL2.82s
precede any repair; unit covers fractions/zero, conflicting owners and invalid
declared numbers. No scalar/scale/source-coordinate alteration is permitted.
Legacy absent-source default behavior is a separate explicit remaining gap, not
permission to claim those values verified. Current actual-boundary source exists.

Parser repair:44unit PASS; actual downloaded source labels now match3/2/2/2,
then the same API test reaches original E-101 CAD failure (not whole-test PASS).
Additional fractional-source PDF predicate genuinely FAILS3.50s: renderer .0f
rounds3.125->3,1.75->2,2.625->3. Initial missing GeneratorInput constructor args
was instrumentation, NOT product RED; corrected input/log retained separately.
Preserve exact declared decimal text with plain non-scientific formatting;
do not change numerical setback coordinates, scale or calculated dimensions.

## Compact Implementation / Remaining Dependency RCA - 2026-10-20

Task identity: Phase28I; Artesia self-review; canonical dirty worktree; no
delegates. Original Goal/Ref80/scale/source/native/live requirements unchanged.
Prospective compact1FAIL3controlsPASS precedes source-profile adoption; actual
explicit-size read bug1FAIL then4PASS; snapshot1FAIL precedes immutable transport.
BoundedLayoutInfeasible distinguishes proven infeasibility from invalid input or
search exhaustion. Finite profile order: original -> compact_v1 -> narrow_v1.
Only standard_preliminary dimensions change. Parking/stair/count/land/setback/
explicit override/protected source remain fixed; no continuous shrink/rotation.

|Room type|compact_v1 wall-centreline m|narrow_v1 wall-centreline m|
|---|---|---|
|Living|3.2x4.0|2.8x4.0|
|Kitchen|2.7x3.0|2.7x3.0|
|Dining|2.7x3.2|2.7x3.2|
|Utility|1.5x2.0|1.5x2.0|
|Bedroom|3.0x3.5|2.8x3.5|
|Bathroom|1.8x2.2|1.8x2.2|
|Hallway|1.2x4.0|1.2x4.0|

These are disclosed product assumptions, NOT regulatory minima, net clear
dimensions, circulation/accessibility approval or signed engineering. Room rows
are actual source; Assumption rows identify profile/reason/per-room rule and
sizes. execute_design_run freezes actual spec-owned source_assumptions with
IDs/text/status into immutable input_snapshot; existing spec assumptions API
readback matches. Architecture calculator/source all11room dimensions agree;
known room-inventory GFA93.26m2, ground room coverage53m2 for original50sqwah.
This is not complete slab/building GFA and does not close whole-house documents.
Public UI presentation/all document assumption disclosure remains UNPROVEN.

### Compatibility Is Not Clean

Pre-setback final compact cohort168unit PASS/newAPI1FAIL8PASS/original3FAIL10PASS,
1041source files stable. Original tests retained. Canonical basic creates and
downloads a complete CAD ZIP, truth/power readback PASS, hash
149864c07663fa5c74dae521429ab759940909a0837fac2bc273e3b419f19e43.
This one case is NOT all-CAD/native/Cloud acceptance. Other original CAD failures:
one-floor E-201-Z03 needs readable label continuation; two-floor E-101 fixed-ink
anchor rejection as traced above. Original7m-front revision remains unproven/
infeasible under finite profiles, not permission for more shrink or setback clamp.

Broader compatibility97PASS2FAIL13.83s, no errors/skips on owned real PostgreSQL.
Initial missing explicit DB env caused25PASS2connectionERROR: instrumentation,
not a Neon outage/product RED; full corrected-environment run retained separately.
No legacy tests edited. Two current failures require separate source work:

1. test_room_program_changes_with_brief_counts_without_stale_rows mutates the
same spec in memory from1floor2bed1bath/no car to4bed2bath/2cars on50sqwah.
Even narrow known room areas111.06m2 exceed its wall-inset site area (below100m2).
Do not restore the former unbounded source or drop requested rooms/parking. Need
explicit infeasible-program contract/rollback evidence, not a blanket success.
2. test_does_not_overwrite_confirmed_rooms changes program/site while preserving
one actual confirmed room. New packing does not reserve that retained room's WCS
envelope; later preservation leaves it in place while other rooms occupy planned
coordinates, and _assert_stair_room_clearance rejects room/room overlap. Owner:
materializer/site planner. Add prospective fixed-room source constraints before
repair; retain confirmed source frame and dimensions, no moving protected data.
This is OPEN, not a fake-green waiver or a claim all protected revisions succeed.

Verification evidence: scratch/report-compact-profile-{red,first,repair,snapshot-red,
frozen}-20261019 plus unit/narrow RED logs; exact source/independent integrity
receipt report-compact-profile-verified-20261019/receipt.json (57owned projects
absent,4actual source checks, source room/calculation parity, strict PDF/XY pipe).
The initial audit assumed absent run.spec_id; corrected reader uses actual
architecture_geometry.spec_id; initial traceback retained, no product RED claim.
Setback guards/precision then changed two producers; the new20Oct frozen cohort
must supersede these older hashes before any current compatibility assertion.

All E-101 orientation/ink, E-201 continuation, protected-room constraints,
complete surfaces/compass/titleblock, source-absent setback defaults, business
PDF/XLSX/BOQ/price evidence, full-suite/Ref80/native/exact-SHA CI/Cloud/live remain
OPEN. Human CAD editing DEFERRED. No push/deploy/Actions upload or Goal closure.

### Latest Frozen20Oct Cohort / Instrumentation Correction

report-compact-source-final-20261020 exits unit0/API1/original1/compatibility1;
1042source files unchanged at completion and reverified after the later resume.
177unit PASS3.46s; original10PASS3FAIL260.76s. Compatibility98PASS1FAIL12.84s:
the impossible1floor4bed2bath2car/50sqwah case still rejects. Confirmed-room case
passes THIS invocation, but previous actual overlap failure is not erased: its
unversioned variant depends on project UUID, so fixed-room source constraints
still need a deterministic regression. No all-protected-revisions PASS claim.
API7PASS2FAIL63.71s includes one instrumentation fault: new directDB check called
load_geometry_from_db with session in project_id position. Use named arguments
matching the actual function signature; rerun all9API checks under a new source
freeze. This argument error is not a setback/engine RED and not suppressed.
The other API failure remains actual E-101 export. No original13tests modified.

Prospective compact API baseline:1assertion FAIL/3locked controls PASS18.52s,
actual original50 Brief422 vs201, in report-compact-profile-red-20261019.
First implementation:3PASS/1FAIL16.41s. Explicit-dimension lock unexpectedly
returns200: materializer reads program.room_dimensions through _extract_scalar,
which intentionally drops bare dictionaries. normalize_room_dimension_overrides
already supports bare/wrapped dictionaries, but never receives the bare input.
This predates compact selection and becomes dangerous when fallback is allowed.
Read this structured field directly; do not broaden scalar semantics or ignore
the failed lock test. Verified-room/engineer-wall locks and original source run
already pass; full downstream CAD still unverified on this compact source.

scratch/report-site-layout-final-20261019:149unit PASS4.23s, new actual API1FAIL
4PASS44.93s, original13API FAIL at original50 Brief422; actual exits0/1/1.
1038source/dependency hashes stable. Full E-101 export fails at SW-C-02-2
anchor inside fixed rectangle;4326expansions is not the3.8M budget ceiling.
Unpatched replay/context in report-site-layout-e101-unpatched-20261019 uses
zero core replacements. The fixed-ink owner is still UNKNOWN; no routing fix.
Independent report-site-layout-audited-20261019 receipt confirms strict PDF
area error2.84e-11m2, paper distance3.43e-11mm, floor-aware XY25fixture/system
paths and96owned project IDs absent. Integrity exit0 is NOT release acceptance.
Physical XYZ/circulation/full-suite/native/Cloud/live remain unproven.

Both solver prototypes (fixed then automatic unconstrained integer search)
exhausted the unchanged1deterministic/5wall-second limits; logs retained. Exact
normal-pattern coordinates use source-size subset sums and obstacle/side lower
anchors, not a snap grid. CP-SAT still owns non-overlap/feasibility; large domain
expansion falls back to unrestricted integer domains, never drops candidates.
Current bounded+legacy layout unit36PASS1.61s. No time budget increased.
Roof boundary lineage belongs to parent RoofPlane; it has no own run/spec FK,
so actual source validation joins the baseline parent, not an invented column.

### New Downstream Sanitary Blocker / RCA Before Any Connectivity Repair

Corrected positive55sqwah actual API2FAIL2PASS15.06s. Brief materializes, but
walls/roof cases fail at actual Run Design500: build_sanitary_route_model ->
_validate_route_connectivity -> _fixture_reaches_system_terminal reports all
fixture systems disconnected. Original50 typed clarification and positive55
7m-revision rollback already pass. No route checks bypassed.

Hypothesis to prove: source-bound translation introduces half-cell coordinates
(.075m); _snap_point does binary float division/round at0.05m cells while route
normalization already rounds points to source0.1mm. Floating neighbors of the
same source point may land in different cells, disconnecting a real terminal.
Add prospective vertex-identity RED before touching this quantizer. Preserve
floor/system boundaries and existing tolerance; no new invented pipe joins.
This only addresses canonical numeric identity, not proof of physical XYZ
port connectivity, which remains an explicit broader Goal requirement.

### Executed Pipe Repair And PDF-Reader Precision RCA

Vertex precision unit3FAIL1PASS before repair; canonical0.1mm Decimal plus
unchanged0.05m cell size fixes numerical neighbor identity, not engineering
tolerance or physical XYZ connectivity. Bounded/layout/sanitary92PASS6.38s;
actual corrected API4PASS15.36s proves source wall/roof containment and both
clarification rollback paths. New default/explicit stair source regression
tests and original50 width-clique proof added without calling them prior RED.

Frozen broader cohort:148unit PASS4.02s; actual API1FAIL4PASS18.90s. Artifact
case reaches real downloaded X3 but independent MuPDF vector oracle reports
area delta0.00014444695429617293m2 vs1e-4, despite boundary Hausdorff distance
0.00014865661769448925 PAPER mm. This is potentially float32 coordinate
readback error at large A1 page positions, not permission to widen tolerance.
Add high-precision structured pypdf ContentStream readback for actual path and
site anchor, retain existing absolute area/physical distance limits, cross-check
against MuPDF and prove old invalid rings still fail. No renderer change for
this reader dependency. Original13scenario API checks all remain assertion
FAIL at original50sqwah Brief422; no original test edited/skipped/suppressed,
and original CAD export checks have NOT executed on this source version.

Structured pypdf double-precision readback confirms actual serialized PDF
area delta0.0001492105213174122m2, not only MuPDF float32 conversion. Thus do NOT
declare the reader correction sufficient. ReportLab path/line formatting emits
limited significant digits at large page coordinates. Public PDFPathObject(code)
plus Canvas.drawPath can retain precise numeric path operands locally, without
global monkeypatches or tolerance changes. Add portable bounded-source PDF RED
then repair boundary/footprint path serialization; rendering/math/scale stay
unchanged. MuPDF geometry.h explicitly uses float coordinates, so retain both
serialized and rendered readback and their strict agreement check:
https://raw.githubusercontent.com/ArtifexSoftware/mupdf/master/include/mupdf/fitz/geometry.h

Serialized-path repair follows portable1FAIL (same0.00014921052132052488m2)
then16source-PDF unit PASS. Subsequent actual PDF meets both UNCHANGED area/
distance limits. Artifact test then stops at a newly written exact float
comparison66.49999999999999==66.5; this is instrumentation, not a physical
defect. Compare to66.5 with absolute1e-10/relative0 (stricter than Goal canonical
numeric tolerance), retain raw value and trace; do not round PDF coordinates,
widen physical gates or count this as product RED. CAD still not executed at
that stop point; rerun actual artifact case after correcting only that assert.

## Implementation Contract / Owner

Materializer owns site-bound source coordinates; renderers remain projections.
Use the existing greedy layout unchanged when feasible, then a proven fixed-size
rectangle constraint solver for bounded cases, not a custom search algorithm.
Evaluate pinned OR-Tools9.12.4544: maintained upstream project, this compatible
release supports protobuf5 used by the existing Google AI dependency family.
Verify dependency resolution before adopting it; no broad AI migration. Model
integer0.1mm source precision, no overlap2D, fixed obstacles, exact room sizes,
wet-side constraints, single worker/fixed seed and bounded deterministic work.
Do not claim architectural circulation, complete wall enclosure or legal/code
compliance merely because rectangles fit. Current setback defaults are source
project assumptions, not a new legal ruling or engineering sign-off.

Primary API references:
- https://raw.githubusercontent.com/google/or-tools/v9.12/ortools/sat/python/cp_model.py
- https://raw.githubusercontent.com/google/or-tools/v9.12/ortools/sat/sat_parameters.proto
- https://developers.google.com/optimization/support/release_notes

## Acceptance Before Release

|ID|Required proof|
|---|---|
|SB1|Prospective RED for feasible6.85x14.85m packing with exact source room dimensions and fixed stair reservation; deterministic across order/project IDs|
|SB2|Actual Brief/run room vertices AND full0.15m wall faces inside declared setback envelope; source stairs and solved roof inside actual lot; all room/device counts and engineering values source-owned|
|SB3|Explicit impossible7m revision returns typed clarification, requested7m unchanged, nine-table rollback; no hidden clamp/default or test suppression|
|SB4|Explicit WCS/protected stair/room geometry never shifted or silently replaced; invalid source produces reconfirmation and rollback|
|SB5|Actual PDF and CAD retain same source frame and exact physical scale; re-run old footprint/frontage/power and relevant regressions with visible pre-existing failures|
|SB6|No unit/API/UI/Cloud/native/full Goal PASS without actual evidence; no mock/skip/xfail/special-case ID branch|

No production/dependency changes at packet creation. Original report36 plus
complete floor/wall surfaces, compass, document layout/business/full-suite/
exact-SHA CI/Cloud/native/Ref80 remain in scope. New solver is a product
dependency only if adopted after RED and verified compatibility.

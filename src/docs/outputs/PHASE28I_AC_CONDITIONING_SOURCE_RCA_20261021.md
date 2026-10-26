# Phase28I AC Conditioning Source RCA - 2026-10-21

## Scope And Authority

Goal ACTIVE, NOT COMPLETE. This implements the conditioning-policy dependency
of FS-C from PHASE28I_FULL_SUITE_RCA_20261021.md, NOT closure of FS-C/pump or the
original Goal. Canonical worktree D:/Linux_Work/SCAFFOLD_canvas_detail, same
existing branch/dirty worktree. No reviewers/subagents, no migration/deploy here.

Read AGENTS, Goal pasted-text plan,28I-PLAN,Phase28SPEC/CONTEXT,Second Brain,
skill router/CAD quality skill, current full-suite RCA, actual report lines174-199,
and direct engine/materializer/placement/schema source. Original report explicitly
excludes automatic kitchen AC too; the earlier API implicit_ac test only covered
parking/utility/hallway and was insufficient for that requirement.
Graph context resolved enrichment/placement/callers; docs graph386nodes/4914edges,
agent BM25 fresh450files/10541chunks,ctx_da53f93b89_0011 and ctx_98fa37d027_0046.
Graphs are navigation, not an engineering/source correctness verdict.

## Confirmed Root Causes Before Production Edits

|Owner|Actual defect / data flow|Repair boundary|
|---|---|---|
|calculators/orchestrator.py::_calc_hvac|Skips ONLY bathroom; every other positive-area room gets default occupants/BTU/unit sizing. Kitchen,utility,parking,hallway become ac_rooms|Frozen preliminary room eligibility policy, not names/project codes or renderer filtering|
|orchestrator.py::_calc_electrical|Consumes hvac.ac_rooms into actual derived AC circuits; explicit electrical.loads of type air_conditioner already replace derived AC inventory|Preserve explicit powers/quantities/IDs/room links. Add selection provenance to calculated default circuits; no deletion from output to hide incorrect input|
|mep_design_basis.py::MEP_EFFECTIVE_DEFAULTS/build_mep_design_basis|No HVAC policy in effective defaults/basis. An unrecorded whitelist could change numerical output without a complete frozen rule contract|Record profile ID and eligible types under HVAC effective rules in the hashed basis; no thermal coefficients/rates changed|
|design_runs.py::execute_design_run -> mep_materializer.py -> exports|Actual calculated circuits feed persistence,devices,SLD,LOAD-SCHEDULE,BOQ,solar/civil and CAD|Prove actual source totals/inventory and file bodies after policy change, with exact lineage. Not a source-correctness claim from200or parser-open alone|

Default eligibility is preliminary design intent, NOT an HVAC installation code
or proof of ventilation, cooling adequacy, selected product or structural load.
Use bedroom,living_room,dining_room with existing living/dining/type-case aliases.
A frozen StandardProfile HVAC policy may explicitly select other room types;
existing explicit electrical AC loads remain authoritative. Do not silently
change their1800W/quantity or force an explicit kitchen installation to disappear.
Validate malformed policy types/IDs instead of silently enabling all rooms.
Empty eligible list may explicitly disable default AC; it is not a missing value.
Candidate room heat-load sizing and explicit installed electrical load are
separate source scopes; do not claim candidate HVAC totals equal an explicitly
selected equipment inventory. Existing explicit unlocated equipment needs the
separate placement/schema repair, not arbitrary room membership.

## Pump Dependency: Deliberately Still Open

enrich_mep_calculations_with_geometry overwrites room_ids with every floor room
for a global pump when estimating Manhattan route length. _room_for_record then
chooses an arbitrary first room. ElectricalLoad,ElectricalCircuit and physical
ElectricalDevicePlacement room FKs are all NOT NULL; placement drafts require
a room and dedicated geometry is always interior. Removing room_ids alone
would leave a missing placement or let the export fallback recreate an indoor
point. That would NOT fix the report's exterior service pump requirement.

DB_GAP_CONFIRMED candidate: these existing mandatory room FKs cannot honestly
represent unassigned/site equipment physical membership. Before a migration,
write real schema/persistence/geometry RED and formalize nullable ownership,
real floor identity and deterministic source-contained exterior service placement
near utility/kitchen using actual site/building geometry. Preserve selected
explicit room assignments, pump count/power, source IDs and installation gaps.
No arbitrary sentinel room, fake exterior room, hidden pump or invented bearing/
clearance claim. The Phase28 no-migration-by-default rule remains in force until
that scoped RCA/RED is complete. Pump membership/outdoor placement remain RED.

## Acceptance And RED Plan

|ID|Level|Required proof|
|---|---|---|
|AC1|MUST|Actual engine default has exactly the5eligible rooms in the report-like3bed+living+dining case; all4unselected types including kitchen excluded|
|AC2|MUST|Aliases/type case and source floor IDs retained; no fixture/project special case|
|AC3|MUST|Policy is immutable/hash-visible; legitimate override changes basis hash and exact eligibility; malformed policy fails explicitly|
|AC4|MUST|Explicit kitchen AC input remains exact power/quantity/identity/room source and is not supplemented by unwanted derived circuits|
|AC5|MUST|Real API/PostgreSQL/persisted loads/devices plus downloaded CAD,XLSX/SLD/BOQ numerical/inventory checks use the same run; no core mocks|
|AC6|MUST|Related calculator/solar/BOQ/placement/CAD/native scale/label regression remains visible; existing unrelated report FAIL is not waived|
|AC7|MUST|Actual RED logs precede production repair; frozen source before/after; native/live claims remain separate|

Unit tests call the real calculator/basis with explicit test specifications.
Integration tests use actual public Brief/revision/design/export/download API
and local owned PostgreSQL; no fabricated core outputs or generator wrappers.
Original full121API baseline already proves implicit_ac RED; add kitchen and
exact inventory/source/hash/explicit override coverage before implementation.
No test suppression, tolerance reduction or routing budget increase.

## Executed RED And Hash Dependency H1 (Before Implementation)

Actual unit/recorded-engine RED16FAIL3.58s,exit1,0errors/skips:
scratch/report-ac-conditioning-red-20261021.log/.xml. Actual API RED3FAIL25.41s,
exit1,0errors/skips: scratch/report-ac-conditioning-api-red-20261021.log/.xml.
1096named source/dependency freeze58261d6af82a11a784a4a87798a599040faba761e35318e91217d7a8cbfc9e5a
verified unchanged after API RED; no production edits at that stage.
Default1P/3P both produced9AC circuits instead of the5eligible rooms.
Explicit kitchen quantities/powers passed then exposed a genuine hash blocker.

H1 owner: mep_design_basis.py::hash_mep_design_basis/build_mep_design_basis.
AMPACITY/RESISTANCE table Python keys are float; json.dumps(sort_keys=True)
sorts them numerically. JSON/API/PostgreSQL keys become str, so the same dump
now sorts lexically. Actual explicit-case source readback (retained under the
RED cohort) rebuilds the original stored9a26e9a393c752656d6c1d6dc575e0a5e9a45fc642f6c0d5379deccc48cd7a93;
hashing transported IDENTICAL payload gives
d6e348d76818c58c743d8137d0ff3622ee418e717a656e7341335d6e74daee75.
Structured comparison after JSON normalization proves payload equality; only
key types differ. This is NOT proof of the old sanitary route-hash root cause.

H1 must canonicalize through the real JSON representation BEFORE sorting and
hashing, retain every value without rounding, reject duplicate serialized keys
(never silently collapse float1.5 and string1.5), and reject non-JSON NaN/Inf.
New basis declares hash_profile=json-string-keys-sorted/1. Never rewrite old
persisted hashes/fixtures or accept either digest merely to turn a check green.
Add actual unit serialization/sensitivity/invalid-key/finite-number RED before
the hash repair. Then validate the same canonical hash through actual API DB
readback, persisted MEP rows and exports. H1 is an approved dependency-first
repair after its own RCA/RED, not a reason to weaken the parent AC/source gates.

## 2026-10-22 Expanded Regression And Next Dependency RCA

Frozen1096 source inventory5c13214a91ffe7a93ab7e78e105fdf72e2a0bda1c8dbbf9c09a05fe45db1dead
verified unchanged after BOTH terminal cohorts. Expanded unit/calculator/two
service modules:1883PASS24FAIL2031.97s,exit1,0errors/skips. Actual8API:
7PASS1FAIL842.09s,exit1,0errors/skips. Full retained log/XML:
scratch/report-ac-conditioning-regression-20261021.* and
scratch/report-ac-conditioning-api-green-20261021.*. The filename green does
NOT change its actual FAIL verdict. No complete regression/CI/cloud claim.

AC defaults and actual persisted/file propagation pass1P/3P, exact5eligible
room-linked ACs. Explicit kitchen power3600W,4500VA,demand3375VA,quantity2 and
DB/composition coordinates pass, but its CAD export returns400/E400001:
Panel field word cannot fit at readable size: 'AC-OWNER-KITCHEN'. No ID rename
or shorter test input is allowed as a substitute for repairing presentation.

AC-ID1 root: electrical_panel_presentation.py::_main_pages fixes CKT at20mm
for1P and3P source-incomplete register. _wrap correctly refuses illegible text;
the missing operation is allocating width from actual source identity metrics.
Keep source ID intact and font2.5mm, all numeric widths/centres and total398mm.
Borrow only the measured extra ID width from DESCRIPTION, preserving at least
its longest indivisible source/header word. Recompute1P grouped header widths
from the same column tracks. If the combined minimum cannot fit the profile,
raise an explicit larger-profile requirement, never shrink/hide/truncate.
Prove multiple long IDs,1P/3P actual CAD+workbook cell bounds/source values,
unchanged short-ID composition and actual previously failing API end-to-end.

VP1 root: cad_rendered_drafting_gate.py::_model_metrics adds a reciprocal
viewport scale for the parallel-ink check without the finite/positive guard
already used by _power_device_annotation_errors. Four actual exported-DXF
mutation cases reach ZeroDivisionError for view_height=0 instead of a returned
blocking scale error. Existing RED is in the expanded log above. Add independent
real-DXF zero/negative/nonfinite viewport controls before repair. Invalid scale
must remain a failed metric, never use an invented fallback ratio or skip it
to claim PASS. Valid-scale metrics and device/source counts must not change.

Other24-case families remain explicit OPEN, not excused as old tests:
2panel oracle/way-layout cases;1obsolete kitchen-default HVAC expectation;
4stair light/control source cases;1pump membership;3private-room access;
1sanitary joint-route overflow;2full-detail reservation expectations;
4viewport cases above;1dimension/wall collision;4SLD intersection diagnostics;
1sanitary intersection. New service cases require their own RCA/RED before
assertion edits. Approved perpendicular crossings are not coincident lines,
but a diagnostic count alone does not prove which geometry is acceptable.

Fresh actual1P/3P API native sources each4files42pages have AUDIT0/0 and
generic drafting/scale/panel/sanitary cell and shared RCP regular-font/arc
checks PASS locally. RCP each16source arc legs. Manual inspection of3P E-201
andE-602 only: orderly labels and no default kitchen AC, but pump remains in
living and3P physical way map/bus/main equipment need source input. Not Ref80
or full engineering approval. No deployed or live-UI proof, no push/upload.

AC-ID1/VP1 additional RED before implementation:
scratch/report-panel-viewport-red-20261022.log/.xml,12FAIL2PASS6.18s,exit1,
0errors/skips,full pytest tracebacks. Four actual calculated CAD/XLSX long-ID
producer cases fail at _wrap. Eight real-DXF invalid scale mutations fail
(including actual ZeroDivisionError); two short-ID composition controls pass.
No ID shortening, font reduction, source deletion or denominator clamp.

First repair probe retained: report-panel-viewport-first-20261022.*,12PASS2FAIL
12.85s,exit1. Long IDs now fit CAD but unconstrained fractional column edges
produce a0.106412mm sliver against existing header/padding tracks; the actual
XLSX physical printer quantization correctly rejects a collapsed track.
AC-ID1 must round UP the required width onto the existing integer-mm table
track grid, not lower the print resolution guard or stretch/narrow Excel.
Self-review also exposes max(single_float) for an empty identity inventory;
add its direct two-layout RED before changing it. Empty inventory must preserve
the input tracks, not invent a circuit or crash this layout helper.

## 2026-10-22 Executed Local Closure Of These Dependencies

Final16targeted PASS13.67s;frozen1098selected937PASS190.81s and actual5API
PASS423.37s,0errors/skips,exits0/0. The previously failing unchanged explicit
AC-OWNER-KITCHEN API now generates and verifies actual CAD/XLSX/SLD/BOQ data.
Actual print-track and empty-inventory REDs retained,not suppressed.
Fresh native default1P42/default3P42/explicit1P40pages:all4files per case
AUDIT0/0,actual physical-scale/cell checks and shared RCP regular-font/16arc
legs per case PASS locally. Manual explicit E-602 whole ID is readable.
Named1098freeze bb42a6da64b64f2305e19d8b40aeafef7328d35b2fa657f6b31df4b44abf414e
verified after tests and native before status-doc edits.16captured test-owned
projects/design_runs/rooms independently absent in the isolated local DB.
No full-suite,Ref80,engineering correctness,Cloud or Goal closure. Remaining
20observations from the24FAIL baseline have not been freshly rerun as a20-case
cohort. Own4viewport cases are rerun and PASS inside937. Pump still OPEN.
Full acceptance matrix,exact commands/evidence boundaries and next tasks:
[current review](PHASE28I_AC_CONDITIONING_SOURCE_REVIEW_20261022.md).

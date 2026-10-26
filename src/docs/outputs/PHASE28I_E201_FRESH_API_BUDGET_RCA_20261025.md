# Phase28I E201 Fresh API Budget Failure

Status:REAL_API_NOT_REVERIFIED / R1_ROOT_REPAIRED_LOCALLY /
PARALLEL_ROUTER_ROOT_REPAIRED_LOCALLY. Full Goal ACTIVE.
Do not treat this as proven geometric impossibility or silently increase budget.

## Observed Source / Failure

Fresh six-case suite:scratch/sanitary-crop-six-api-20261025,first case
brief-default-one-floor-1-2-1. Actual Generate response400,E400001:
E201 CAD_TEXT_LAYOUT_OVERFLOW,path_expansion,1,151,549sheet expansions of
3,800,000,elapsed64.000seconds of64.0,search_inconclusive=True.
Failed source is actual water_heater WH-C-08-1 at(3675.0,6319.4)model mm,
source ID25673444-ee05-54c0-bfa4-82f483f62fdd,Room2fd82f2d-288c-41a1-b455-06ef5309a22b.
Captured source-input/source-readback/generate-response JSONs under caseco0.
These identities locate evidence,never production special cases.
At discovery,next two-floor and canonical-basic cases returned200;their full
post-download assertions still require terminal suite outcome. No rerun/skip
or saved-file substitution of the failed case. Full traceback in terminal log.

## Owners To Trace Before Fix

discipline_dxf_package._draw_rcp_room_paper_callouts creates one shared
AnnotationSearchBudget across static rail measurement,layout attempts and
joint plans. _draw_rcp_room_paper_callout_attempt measures rail travel/anchors,
then calls orthogonal routing. orthogonal_annotation_route.AnnotationSearchBudget
enforces both state/time limits;route_orthogonal_annotation path expansion
checks it. Confirm callers/requests before changing the algorithm.

Router file SHA2568000a5b1870d682a8344443f7ade9016c735acde6319cbb4ad5ed4c3e44e3d37
matches prior passed expanded API freeze. This only proves router bytes unchanged,
not that all geometry/source/ordering/runtime conditions match. Sanitary crop
fix changes only fixture-label selection;do not assert universal non-regression
from that disjoint location alone. No complete root cause assigned yet.

## Required Next Work / Acceptance

1. Complete existing actual suite;preserve exact failed source and traceback.
2. Reproduce this frozen source under original budget. Captured pre-export
   source lacks persisted export identity;use truthful local regeneration
   identity/binding,never label diagnostic regeneration as API/Cloud proof.
3. Map actual requests/static obstacles/landings and work per routing phase.
   Distinguish retry/ordering/search-graph inefficiency from blocked geometry.
4. RED at the confirmed dependency,then general algorithm/performance fix.
   Do not hardcode source ID/coordinates,raise time/state ceilings,move device,
   shrink text/clearance,change approvedA2/1:100,hide heater or waive guard.
5. Real6API/source/DB/download/native/readability/all relevant regression and
   exact-SHA CI/Cloud/live. No deployment until local blockers resolved.

Sanitary crop72rotated-profile controls PASS,previous1026related PASS and
old-source native44 do not waive this new current API failure. Bathroom B1
component register32rows is planning input,not delivered B1-B10 acceptance.

## Terminal Six-Case Outcome / Second Independent Blocker

Actual suite finished4PASS2FAIL456.47s,exit1,0errors/skips. Terminal full
tracebacks:scratch/sanitary-crop-six-api-20261025.log;matching XML and all
source/generate-response records retained.1151runtime inputs/dependencies
verified unchanged after terminal execution. Freeze034f9183fbdcf44e01aef180a0f9795ab744a6c8dfc14d4d2e4b100e9d180611.
Passed:report-two-floor,canonical-basic and two real stair-hosted API cases.
Failed:first default one-floor E201 timeout above;protected expanded P201 fit.

Expanded actual response400,E400001:P201(sanitary_plan) bounds19077x20573mm
exceed allowed A3 scales,requested1:50,allowed50/75/100,twists0/90,usable paper
308x163mm. Captured sourceco3 room bounds floor1[2375,6005,13925,19635.1]mm,
floor2[2075,3075,7875,15735]mm. Room source alone is smaller than failed final
bounds;this does not prove which non-room geometry/annotation is responsible.
Trace _render_discipline -> _normalize_text_for_scale -> _select_viewport_solution,
actual per-entity extents/static notes/routing/stair context and declared paper
contract. Do not simply delete a label,ignore outliers or lower scale minimum.
Root is not yet confirmed. Keep this as separate P201 fit dependency,not E201
routing or proven sanitary-crop regression. Compare equivalent frozen sources,
not different randomly created projects,when attributing causality.

Next ordered tasks:R1 isolate exact P201 source/ink extents and create RED
at that owner;R2 reproduce E201 requests under unchanged shared budget and
prove general efficiency/placement fix;R3 all6real API plus affected regressions
and native current outputs,then original Ref80/bathroom/CI/Cloud/live gates.
No deployment while either current export blocker remains.

## R1 Exact P201 Root Confirmed Before Implementation

Read-only Python debugger observes actual DXFGenerator frames before discipline
rendering,then calls real sanitary renderer directly(no mocked/replaced core).
Fresh local diagnostic export UUID is explicitly NOT a persisted API identity.
scratch/diagnose_phase28i_sanitary_fit.py reproduces exact19077x20573 failure
in8seconds;diagnostic p201-failed-source-entity-extents-20261025.json/log.

Minimum x/y entity is A-ANNO POINT at(0,0),from CompositeAssembler.add_anchor.
Its docstring says DEFPOINTS but real code creates plotted A-ANNO provenance.
It has lineage strings,not building geometry. Current test contract forbids
DEFPOINTS graphics;do not move it to that forbidden layer. Store full lineage/
anchor-coordinate metadata in a named non-graphic XRECORD,not a fake hidden
text/graphic. Existing actual geometry and source annotations remain unchanged.

Maximum x and y are WCS_NORTH lines/text. _render_discipline creates north
before sanitary callout extraction;it remains at stale pre-extraction extent.
Actual same post-detach entities without audit POINT and north have bounds
[1425,3755,14275,20105.1],12850x16350.1mm,which fit allowed physical scale.
Without audit POINT alone,stale north still produces17651.8x16818.5 and fails.
Both roots must be repaired:metadata separation plus north position recomputed
from final actual sanitary ink before scale fitting and after text normalization.
Keep true north vector(0,1),symbol/source tags and all geometry;no ignored physical
outliers or enlarged/changed scale to evade fit. Do not change E201 routing here.

RED first:lineage roundtrip/no graphic extents plus translated sanitary plans
with stale north and actual final fit/unchanged geometry. Then replay exact
failed source,all affected regressions and native;E201 remains separate OPEN.

## R1 Local Repair Evidence

New test_phase28i_lineage_north_fit:real4FAIL4.24s before code,then4PASS3.05s.
XRECORD roundtrip preserves full lineage and1010anchor coordinates without
adding any model-space entity. Real physical geometry extents are unchanged.
Sanitary north positioning uses final actual ink before initial scale choice
and after text normalization;only its translation changes,true-north vector
and symbol geometry stay intact. Cropped/other-discipline views unaffected.

Exact same failed expanded source through real sanitary renderer now completes
all15layouts,2703271bytes,no fit exception. Output
scratch/p201-fixed-source-entity-extents-20261025.dxf;diagnostic JSON/log match.
Independent serialized P201 viewport ratio100.0,twist90;originPOINTcount0.
This is component diagnostic,not full API/package/native/Cloud acceptance.
Ruff4scoped filesPASS. Broad regression and exact failed one-floor regeneration
still required;R2E201 is not considered fixed by R1 success.

## XRECORD Schema Correction Before Native Acceptance

Additional official Autodesk verification found first implementation reused
XDATA group codes1000/1010 inside XRECORD payload. ezdxf roundtrip accepts it,
but that is not native correctness. XRECORD uses normal groups1..369;use1for
lineage strings and10for anchor point. Add explicit schema RED and update the
overly narrow roundtrip test before correcting producer. Never claim a local
green run proves native validity of this initial representation.
Primary source:Autodesk XRECORD(DXF)
https://help.autodesk.com/cloudhelp/2023/ENU/AutoCAD-DXF/files/GUID-24668FAF-AE03-41AE-AFA4-276C3692827F.htm
and current2026ActiveX XRecord remarks
https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-ActiveX-Reference/files/GUID-AF9C01F7-5BD9-4AF8-AB63-F58A997A5258.htm.

## R2 Exact One-Floor Replay / Downstream Sanitary Selection RED

After R1/schema/ink changes,actual failed one-floor source full regeneration
traverses E201 under unchanged router budget,then fails at sanitary paper joint
selection. Not full export/API/Cloud PASS and not proof all E201 cases repaired.
Raw:lineage-north-r2-onefloor-replay-20261025.log,exit1,source/dependencies1152
verified unchanged. No returned package substituted. It reports16plans,312/312
selection steps,candidate_search_exhausted=True,0pooled path expansions,not a
64second E201 time error. Need separate feasibility/order/selection-pool RCA;
do not assume bigger local cap is the fix or raise total sheet work budget.

Read-only real sanitary component trace captured13actual requests,obstacles,
landings and policy on P201,bounds[11,73,409,286]paper mm,approved crossings,
parallel ink clearance0.5mm. Snapshot pinned in tests/fixtures with SHA256
7c9c136e6064e0cd5d1fc4eff43a3bf6cf24bc6cdd851a01e873847e296e5649.
No core function replacements/mocks;source capture is not API acceptance.
New unit test replays real routing data under original3.8M/64s budget and
requires exact request inventory/endpoints,orthogonality and independent
Shapely obstacle clearance. RED required before next routing implementation.

## Sanitary Selection Starvation / Bounded Repair Allocation

New actual request testRED1FAIL3.54s reproduces exact16plans/312steps/0path
expansions. Read-only candidate-matrix observation then tests first unchanged
4options/request domain inside original3.8M/64s ceiling:completed CSP918steps
proves no compatible assignment within that hint domain,not sheet impossibility.
Diagnostic:sanitary-actual-selection-pool-analysis-20261025.log;not API PASS.

Root control flow:route_orthogonal_annotations spends ALL selection_budget on
initial hint selection when crossings allowed,then while selection_budget>0
skips conflict-directed candidate repair entirely. Strict-crossing branch already
reserves half of the SAME budget. Apply that same reserve for approved annotation
crossings;do not raise312total/24plans/3.8Mstates/64seconds. Real new paths must
still clear actual ink/trunk guards. Actual-scene RED must turn green under
unchanged total limits before any routing fix claim.

Reserve-only experiment stillRED:24plans,156/312selection steps,0new candidate
routes and0path expansions. Further owner:plan_options always stops after any
clear preferred hint,even during a simultaneous conflict repair of a proven
incompatible hint domain. A cut repair must be allowed to search one real
alternative under existing pooled budget,retaining existing hints too. Skip
empty cut fences rather than spend attempts reproducing the unchanged domain.
No new attempts/states/time allowance. This is incomplete until actual RED passes.

## Rejected Routing Experiments / Next Root Contract

Reserve-only and forced-alternative experiments did NOT pass actual scene and
are reverted surgically. Router SHA restored EXACTLY to
8000a5b1870d682a8344443f7ade9016c735acde6319cbb4ad5ed4c3e44e3d37.
No unproven budget/retry/search changes delivered. Both raw RED logs retained.
Observed source pair:anchors(144.5892817433845,142.3) and(189.25594841005116,142.3),
landings at x77.98599066044025/109.04703135423611,y97.38392261507671,
4mm vertical landing entry ends at y101.38392261507671. All preferred options
share that final horizontal approach height. Dynamic conflict fences can cover
the other source anchor or landing entry as solid rectangles,so A* never starts.
Approved annotation policy permits perpendicular crossing,not parallel overlap.
Next MUST prove a minimal source-on-other-leader perpendicular-departure RED
and actual scene,then separate parallel-only dynamic leader constraints from
solid text/symbol obstacles. Reuse original pooled state/time/plan caps. Strict
wiring/pipe/default crossing behavior must remain unchanged;final no-shared-ink
and fixed-text/circle guards stay. This is not permission to ignore obstacles.

XRECORD native schema RED2FAIL3PASS4.84s now corrected:normal1strings/10point,
not XDATA1000/1010. Latest focused lineage/retained sanitary/joint-leader suite
311PASS46.97s,exit0,RuffPASS;primary positions/font sizes preserved,reference
baseline independently checked from actual glyph probe and>=0.5mm ink gap.
This supersedes initial schema claim above;new native validation still pending.
Final broad run explicitly includes actual-scene RED;must report FAIL honestly
if that remaining defect persists,not omit the new test for a green summary.

## Parallel-Only Leader Root Contract Before Implementation

Final frozen related run r1-sanit-ink-final-verified:1748PASS1FAIL270.32s,
0errors/skips. The failure is the enabled actual13request scene,not a suppressed
case. Path helper and joint owner still disagree about approved crossings:
plan_approved_one and simultaneous-cut repair append dynamic line Bounds to
fixed rectangle obstacles. A source sitting on another leader is then rejected
by the point-clearance check before search (0expansions). This cannot be fixed
by more states. Tests must prove rotated minimal scenes plus the retained actual
scene,strict default and real fixed-ink rejection before claiming closure.

Change scope:orthogonal_annotation_route route_orthogonal_annotation,
completed_fixed_path/preferred_options/plan_fixed_landing/plan_options,
plan_approved_one and candidate-cut dispatch. Keep dynamic parallel-only ink
separate from solid fixed text/circles; index its same-axis exclusion in A* and
include its geometry in the visibility grid/cache key. Perpendicular crossings
may pass,parallel overlap/near-coincident spans may not. Validate committed
landing legs too. Defaults remain no dynamic constraints and strict joint mode.
No source,scale,font,clearance,total budget or final-validation waiver.

Minimal first draft6PASS was NOT adequate RED:the planner could reroute the
first leader around the other. Retained that raw observation and corrected the
scene to explicitly own its existing committed landing segment. That produces
4rotated real failures/2strict controlsPASS3.69s,0path expansions,matching the
actual source-on-dynamic-fence symptom. No production edits before that RED.

Implementation now has an optional parallel-only segment channel,normal fixed
rectangles/circles unchanged. Dynamic constraints participate in preferred
validation,A* same-axis edge checks,visibility-grid detours,committed legs and
completed cache key. Approved joint mode passes those constraints separately;
strict/default modes still pass fixed fences. Search rejects even sub0.01mm
positive parallel spans,so grid subdivision cannot disguise final merged ink.
Final independent source/landing/orthogonal/simple/fixed-ink/shared-trunk checks
remain. No attempt/state/time/selection allowance raised and no source moved.

Initial4rotated controls plus2strict controls and actual13request scene7PASS
3.10s. Added independent Shapely bounds/simple/circle/fixed-text/shared-ink
oracles to actual scene and more committed-leg/invalid-input/subdivision tests.
This is local routing evidence only;whole new package/native/API/Cloud unproven.

Focused broader run376PASS3FAIL61.97s. Two were interface-contract tests:
cache-key assertions omitted new dynamic segment key,and a strict legacy test
wrapper did not accept optional new keywords. Preserve strict default call
shape when dynamic constraints absent;extend cache-key test with exact dynamic
geometry miss plus existing cap/lifetime guards. Third test expected full
router to fail a historical incompatible hint domain;new algorithm legitimately
routes it. Keep independent exhaustive hint-domain rejection,then demand complete
real detours with independent exact-source/fixed-ink/simple/no-shared-ink and
0.5mm parallel-spacing tests. No historical bad route is accepted or overwritten.
Updated38focused controlsPASS6.64s,RuffPASS. No integration/E2E mocks added.
Reference-baseline metrology assertion strengthened to abs1e-9,rel0.

## Terminal Broad Result / Separate Protected-Layout Failure

parallel-leader-final-related-regression-20261025:1765PASS1FAIL272.26s,
exit1,0errors/skips;1155runtime/dependency inputs verified unchanged after run.
Freeze32063dc01819024e71541f898b1e0f91aede29564310fbe7f38f6a491b76d678.
Actual13request scene and all new dynamic/retained routing controls pass.
The remaining failure is NOT the old sanitary joint selection:
TestBriefMaterialization.test_confirmed_wall_protects_the_whole_room_geometry_unit.
It raises SiteInputError at materialize_brief_to_rooms:1897,after
select_site_room_program.fit -> generate_layout -> place_fixed_rooms:199 reports
CP-SAT INFEASIBLE. Source changes wet_core_right after confirming one wall.
No routing function is in that traceback. Keep failure enabled,not a green run.

Confirmed test nondeterminism owner:test_project creates random UUID;
test_spec_1floor omits program.layout_variant;select_layout_variant intentionally
uses UUID parity for unversioned legacy specs. Thus initial source can be left
or right,while second call always requests right. Inherited test never records
which transition it exercised. This is NOT yet proof test is wrong or layout
solver is wrong. Preserve legacy compatibility;do not remove locks,shrink source,
force project parity or accept any exception merely to make green. Next isolate
explicit initial left/right and capture exact actual source/structured error,
then prove whether required public contacts are feasible with the protected
unit. Valid source conflicts must be explicit clarification plus DB immutability;
feasible source must generate without moving locks. RCA/RED precedes changes.
Fresh full source replay is running separately under the same frozen revision;
its result is not inferred from1765local passes. No deployment/Cloud claim.

## First Failed Source Full Replay After Parallel Root Fix

parallel-onefloor-full-replay-20261025 completed exit0,truthPASS/errors[],
source unchanged;1155runtime/dependency inputs verified unchanged after run.
Original captured API source SHA
fc95eda0eeb2ce64a91feb3f3a8831a8af27bc35a0657565cc016e615e104369.
Complete new local package0eed225bf1665358c0693c5c814dc92cc627eb6dca6d5b11ec2652b82f9205b7.
New genuine local export IDf08fde89-8ffa-4ab9-b051-ad1a267c7505 is NOT persisted
API identity. This is LOCAL_FROZEN_REAL_API_SOURCE_REGENERATION_NOT_NEW_API_OR_NATIVE.
It traverses original E201 and sanitary failure without value/source/scale/cap
waiver. Current native probe has started for the same ZIP under disclosed
LOCAL_ONLY_FROZEN_API_SOURCE_REPLAY;not yet terminal at this checkpoint.

## Current Native38 / Metadata Readback / Honest Remaining Gates

Native same new ZIP completed all4primary files38pages:A8/E21/P7/S2,
AUDIT found/fixed0/0 before save and after reopen. Reader outputs
parallel-onefloor-native-readers-20261025.json:38sheets,drafting/physical-scale/
panel/sanitary-schedule errors[];RCP reader26arc legsPASS/errors[]. Same1155
runtime/dependency inputs verified unchanged after these probes,before status
documents. No new actual API/Cloud request,not a deployment or full Ref80 claim.
P201/E201 actual native PNGs directly inspected;no drawn-over evidence.

First metadata diagnostic incorrectly assumed every primary file owned a named
lineage record;it failed Source lineage records missing. Actual original ZIP
inspection proves only dxf/floor-1.dxf owns SCAFFOLD_LINEAGE_F1;primary files
use their existing per-entity/title lineage,not that record. Corrected diagnostic
scope to the actual legacy owner,not by accepting an absent required record.
Actual legacy DXF ->native save/reopen/AUDIT0/0 ->fresh read-only AutoCAD process
readback verifies six exact group1texts plus group10point and unchanged DWG hash.
parallel-onefloor-native-legacy-lineage-20261025.log:PASS1file1record,exit0.
Receipt:acceptance-runs/parallel-onefloor-legacy-roundtrip-20261025/
lineage-readback/receipt.json. This closes this source's named-record native
persistence check,not all legacy visual/scale acceptance.

Legacy plot probe failed honestly at canonical layout-ID security guard:
floor-1 requires unique canonical sheet IDs; refuse DSD injection.
Old Layout1/E-SLD/RCP-F1/etc names do not meet primary A-123 pattern. No guard
removed,layout renamed or failed plot marked PASS. Subsequent explicit
RoundTripOnly diagnostic says NO_PLOT;its scope records that limit. Full legacy
plot/readers remain OPEN. Log:parallel-onefloor-legacy-native-20261025.log.

New Obsidian gallery2026-10-25 Parallel Leaders - Frozen Source Native CAD
Snapshot has38exact native images with short drawing-title captions. Publisher
requires explicit --frozen-replay receipt,actual source/ZIP/identity hashes,
full primary/native/reader/font checks and NOT_NEW_API labeling;default API-only
path unchanged. Never relabel old successful API/native44as current proof.

Standalone read-only protected-layout failure diagnostic happened to1PASS6.81s;
it is NOT a repaired broad failure and generated no failure receipt. Original
1765PASS1FAIL remains authoritative. Need explicit left/right initial inputs,
not random repeat-until-green. Full original Ref80/bathroom/calculator/mapper/
finish/source/scale/full regression/native/API/CI/Cloud/live remain required.
No uploads/push/deploy/remote DB changes. Goal ACTIVE,not blocked or complete.

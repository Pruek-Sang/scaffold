# Phase28I Public Layout Source Repair - 2026-10-24

## Task Identity

Artesia self-review,canonical SCAFFOLD_canvas_detail,Goal ACTIVE. Previous turn
was actual progress on false-complete evidence,not repaired access. This batch
repairs source placement/door generation and the crop dependency exposed by it.
Full original CAD/scale/Ref80/native/CI/Cloud/live scope is not reduced.

## Authority References

AGENTS/ROADMAP/STATE/28-SPEC/28-CONTEXT/28I-PLAN;Goal attachment;original vault
A201/A202;CAD quality skill;AGENT_GRAPH_TOOLING;CAD_DOCUMENT_SKILL_ROUTING;
LIVE_ACCEPTANCE_TEST_PROTOCOL/REVIEW_PACKET_CONTRACT. Detailed pre-code RCA,
dependency contracts and RED logs remain in
PHASE28I_PUBLIC_CIRCULATION_RCA_20261024.md,Placement Source RCA and following
sections. No external reviewer/subagent/provider. No third-party runtime imports.

## Root Cause And Changed Owners

- residential_site_program.select_site_room_program previously accepted any
  bounded rectangle packing. It now requests proof of public door access too.
- layout_engine.generate_layout now reflows requested preliminary layouts on
  access failure even when they already fit the site. Default legacy projection
  and generate_layout_from_boundaries remain unchanged. Brief materialization
  requests the new source rule before persistence/calculation/export.
- bounded_room_layout.place_fixed_rooms optional public-access model preserves
  fixed dimensions/obstacles and uses actual facing-wall contact with enough
  aperture for existing minimum door width and edge clearances. Public Rooms
  form a rooted tree;private Rooms attach as endpoints,not required transit.
  Explicit pairwise separation propagation/hints improve solving under the same
  1deterministic-second/5wall-second limits,one worker and seed0. UNKNOWN never
  becomes INFEASIBLE or activates another compact profile.
- opening_layout selects public-public edges before private attachments. Tiny
  binary-float comparison error no longer drops a source-valid threshold door;
  derived aperture widths floor to whole mm instead of rounding above available
  wall interval. Actual.7m door/.1m edge rules remain. New preliminary source
  provenance uses brief_room_public_topology_v2 and entry_v2;historical source
  bytes/confirmed geometry are not rewritten.
- cad_package_contract._power_coordination_bounds includes actual power-device
  coordinates as well as Rooms before existing source crop/context/density
  planning. This retains roomless stair switches/pumps after reflow. No missing
  coverage guard was disabled,no fake Room and no switch coordinate change.

## Acceptance Contract

L1 MUST actual source programs/private targets have public door paths across
1/2floors and all3variants,with fixed dimensions and no overlapping rectangles.
L2 MUST keep explicit dimension/parking/protected-source locks,source counts,
finite disclosed profiles and original solver budgets.
L3 MUST actual API/DB original3access cases and independent Canvas/source proof.
L4 MUST all3actual complete CAD exports retain devices/full detail/scale/Power/
RCP and exact download/DB/source lineage after changed geometry.
L5 MUST original full regression/native/Ref80/exact-SHA CI/Cloud/live before Goal
completion. Public door graph is NOT physical stair/door-sweep clearance approval.

## Verification Log

|Receipt basename under scratch|Actual result|Meaning|
|---|---|---|
|public-room-packing-red-20261024|6FAIL5.64s,exit1|Actual profile/layout/opening paths before repair|
|public-room-packing-first-20261024|5FAIL1PASS12.52s|Initial solver model within existing budget|
|public-room-packing-propagation-20261024|2FAIL4PASS2.88s|Remaining actual opening materialization failure|
|public-door-numeric-red-20261024|4FAIL1PASS2.37s|Real threshold/aperture controls before numeric repair|
|public-room-packing-hook-20261024|42PASS2.74s,exit0|Opening/source controls;overlaps107below|
|public-room-packing-api-20261024|4PASS22.89s,exit0|Original Utility/Bedroom/Bathroom access + public status|
|public-room-profile-contract-red-20261024|1FAIL10PASS3.10s|Disclosure omitted public-access selection reason|
|public-room-packing-controls-20261024|107PASS6.16s,exit0|Related source/layout/opening/profile controls|
|public-room-packing-all-calculators-20261024|603PASS3FAIL6setupERROR10.12s,exit1|Historical fixed-layout/stair adapter cases still open|
|public-room-packing-full-export-20261024|2PASS1FAIL314.66s,exit1|Actual reflow exposed E202 source extent omission|
|public-power-crop-red-20261024|2FAIL3.68s,exit1|Actual switch ink outside crops at0/90degrees|
|public-power-crop-controls-20261024|7PASS3.64s,exit0|Crop and existing density controls|

Fresh export confirmation3PASS377.09s,exit0,0errors/skips:
scratch/public-room-packing-export-confirm-20261024.log/.xml. All3actual
source/public graphs are complete with no blocked IDs,and downloaded truth/
Power/RCP/DB equality checks execute. Broader mapper267PASS12FAIL896.78s,exit1,
0errors/skips:scratch/public-power-crop-mapper-regression-20261024.log/.xml.
No full-suite claim. Earlier1120input/dependency freeze
518d3afde1f26b0df2b4b1cf648d7498307a18f2075031f3dd7e917326ed7a55
verified unchanged across the failed export cohort before the crop repair.

Old4profile assertions assumed rectangle-only feasibility. Corrected only after
RCA/source proof:5.85m requires existing narrow profile,6.85m compact,8.85m keeps
original dimensions. Exact new profile/dimension assertions and protected6.85m
negative retained;no broad acceptable-name set or fixture-data rewrite.

## Evidence Matrix

|Requirement|Evidence|Status|Gap|
|---|---|---|---|
|L1|6actual source-program variants/independent graph and actual API|PASS locally|Not physical clearance|
|L2|107selected controls,explicit overrides/parking/immutability|PASS locally|Full regression still required|
|L3|Original3access/API Canvas4PASS|PASS locally|Not deployed live UI|
|L4|Actual3full exports377.09s,source/ZIP/DB/Power/RCP parity|PASS locally|Not Cloud/native/Ref80|
|L5|Calculators3FAIL6ERROR,mapper12FAIL,native1FAIL|FAIL/NEEDS_EVIDENCE|Full Goal remains open|

## Known Risks And Unverified Items

The actual stair shaft/access surfaces still require coordinated public approach.
Do not replace that source work with a painted corridor or report public graph
complete as walkability certification. Six historical stair fixture calls omit
current source inventory;three historical topology cases replay fixed bad room
coordinates without current placement. They remain enabled until their precise
adapter/test contracts are corrected with preserved historical negative evidence
and real current-generation positive proof. No waived failure/zero-regression.

No new migration,remote DB/production RAG mutation,push/deploy/Actions upload.
Human editing/business correctness DEFERRED,not PASS. Keep old native galleries
labelled historical until fresh exact artifacts are opened/plotted and inspected.

## Current Native And Source Physical Checkpoint

Actual new two-floor source ZIP661669bytes SHA256
276af58aee79939f268b91f56f8685abe8497bf7800a8fc685c415877086a894.
Other confirmed exports:co0=547995bytes,d83e77aebca6e73721e5406429b9ea9421e4040b867d6a03a62bbfbfa3c16f79;
co2=552340bytes,856cc65e1b3f47d5c082e84cc2ec11a72eb275ce6fa77fff40187bc976aca4a9.
co0/co1/co2 refer to test_phase28i_report_actual_coN under the confirm directory.

scratch/acceptance-runs/public-layout-two-floor-native-20261024 contains actual
AutoCAD4files:A9/E16/P12/S2pages=39. All open/save/reopen AUDIT0/0;source hashes,
DWG/PDF/image identities in local-native-probe.json. Generic native report
scratch/public-layout-native-generic-20261024.json remains FAIL:
CAD_NATIVE_MODEL_INVENTORY:E-202-Z02 insufficient independent stair_overhead
axis constraints. All visible single overhead-line endpoint/dash checks pass,
endpoint error0.0122674mm versus0.05mm tolerance,but this does not satisfy current
two-axis guard. No line hidden/no guard waived. Separate exact RCP reader
scratch/public-layout-native-rcp-20261024.json PASS18actual source arc legs,
errors[]. Twelve font-session receipts confirm exact resource release and
unchanged font/registry;no registration repair repeated. Not Cloud/native PASS.

Actual current source stair-contact readback exit1:
scratch/public-layout-stair-contact-20261024.log. Lower/upper public surface gaps
1700/3220.1mm,each0mm contact versus1000mm actual profile clear width. The room
access repair is real but NOT physical stair approach completion. Next source
planner must coordinate preliminary stair location/reservation/floor landings
with actual public-room surfaces,while protected/explicit stairs stay locked.
Do not fill unsourced slab/corridor polygons or move only rendered geometry.

Mapper12failure families require individual source/test-contract RCA before
editing assertions:1rotated3F joint-leader planning;2full-detail reservation
expectations;1power dimension/wall collision;3pump quantity/Room ownership;
4SLD zero-crossing assertions despite approved crossings;1sanitary leader
intersection. All named failures/full traces retained in JUnit/log. Not silently
classified as preexisting,waived or fixed by new crop coverage. Historical
calculator3fixed-geometry and6stair-adapter failures also remain enabled.

Current1122named source/dependency freeze SHA256
a09552ae1d24e3193a8af521555600bf51da178b320861c181676476fbe90559 verified unchanged
before final status-doc edits. This is listed-source evidence,not complete
dirty-tree/native-runtime or exact-SHA Cloud closure. Independent read-only
cleanup:scratch/public-room-packing-cleanup-20261024.log,10owned project IDs,
projects/design_runs/specs/floors/rooms all0. No remote DB mutation.

## Visual And Vault Evidence

New actual native39PNG gallery:
CAD Design Review - Phase28I/Artifacts/2026-10-24 Public Layout - Native CAD Snapshot.
Every copied image hash matches the native receipt;short actual sheet titles.
Latest Snapshot now links it and explicitly marks native/regression gaps. Earlier
note body/comments preserved. Actual A201/A202/E201/E202 images inspected:public
room doors now reach from public spaces;power codes/legend/detail links visible.
Stair access remains visibly disconnected and must not be called Ref80/physical
clearance acceptance. Full per-sheet visual/domain review remains open rather
than inferred from these four inspected plans.
Original report append preserves all242868prior bytes;new245246bytes SHA256
154ac9b9e1c4c5d0316c528da11e578764db64fd087e6c152f855676ca766f2a.
Final mapper-result append will have its own exact prefix guard.

Final mapper append preserved all245246prior report bytes exactly;new246294bytes
SHA25600fad4a7b4f71b9928d8cb5e758b3694594ef1c35a69966411634596fab4eb97.
Backup:scratch/vault-report-pre-public-layout-final-20261024.md. Latest Snapshot
keeps its original heading and entire prior body unchanged after the inserted
current section. Copied39images have exact native-receipt hashes,no image edits.

### Self-Review Disposition

SOURCE_LAYOUT_ACCESS_LOCALLY_CHECKED. Full Goal/release NOT COMPLETE.
No push/deploy/Actions upload. Source/crop guards retained. Refresh canonical
CodeGraph/docs graph/Graphify/local agent BM25 after final docs,not product RAG.

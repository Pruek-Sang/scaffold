# Wet Detail Numeric Ink And Neighbor Wall RCA

Status:LOCAL_API_NATIVE_REPAIRED;Goal ACTIVE,full scope unchanged/not released.

## Actual Reproduction
Expanded protected-hallway actual Brief/DB/Generate/Download:1PASS141.49s.
1163runtime/dependency inputs unchanged;freeze manifest8b6638496e5ef0b0af8c243ac5cd937d5b941fbf71fd3631d1c7f8fa453ce087.
Downloaded ZIP2fb1b1515764cea452d34b61c067e49bd26dedec82669de19c3b98aa46e98ae0.
Source b20555e2ebffa3de6c8239f5275f9c06c763f14ab72d51cc827ec9691053614a.
Actual AutoCAD open/AUDIT/save/reopen/plot completed44pages A9/E18/P15/S2.
Native generic reader FAIL:P702 IG-CRIT-DIMENSION-GEOMETRY count1,2200.
All scale/sanitary schedule/panel numeric readers PASS;RCP21arc legsPASS.
Raw receipts:dimension-outboard-expanded-api-20261026.log/xml;
dimension-outboard-expanded-api-native-generic-20261026.json and native-rcp
JSON under scratch/. Native root:scratch/acceptance-runs/
dimension-outboard-expanded-api-native-20261026. This is NOT Cloud acceptance.

## Exact Cause / Correction Of Initial Observation
Initial visual commentary incorrectly called this a Floor drain leader.
Read-only actual-DXF coordinate inspection proves TWO neighboring source wall
edges F7D/F7E intersect room-6-length numeric2200:bounds
(7487.389509673116,11722.216477651767,7568.860490326884,11947.783522348233).
Edges:(7875,11760)-(6675.1,11760) and(6675.1,11910)-(7875,11910).
Wall owner differs from the selected room. No leader fault inferred from this
gate,which explicitly tests dimension text against wall/grid geometry.

discipline_dxf_package._wet_room_detail_source correctly retains neighboring
continuous wall ink and source-owned dimensions. _reflow_sheet_annotations
invokes _move_room_dimensions_outside_adjacent_rooms only for floor_plan and
power_plan,not wet_room_detail. Hence imported detail dimensions keep the
original colliding presentation coordinate despite new source context.
Do not remove walls,dimensions,fixtures or change measurement/source endpoints.

## Red-First Repair Contract
Capture exact delivered sanitary DXF/contracts. Replay the actual wet-room
annotation entry point,serialize/reopen,independently test all dimension glyphs
against real wall/grid segments at1mm paper clearance;assert exact points,
measurements,source tags,text size,viewport scale and source wall geometry.
Retain all four detail views as controls. First run must expose nativeRED on
current code. Then include wet_room_detail in the existing dimension owner
reflow path. Verify actual crop/capacity and new full-source/native output;
if generic lanes cannot fit,solve measured presentation,not source movement.
No budget/scale/font/accuracy waiver. Native44RED retained immutable;no gallery
publication claiming it PASS. Full regression/Ref80/bathroom B1-B10/old-run
compatibility/exact-SHA CI/Cloud/live remain OPEN.

## Proven Serialized RED Before Production Edit
Exact sanitary DXF e4b4e63d14674dbae2ee17170a735b976565bbc5329efc72c1fcaea60e47d65f
captured with original contracts/lineage into backend fixtures. New actual-file
test calls wet_room_detail reflow,serializes/reopens and independently intersects
Shapely wall/grid segments with glyph boxes expanded by actual25mm model(1mm
paper). It also asserts both dimensions/source endpoints/tags/styles,all walls
and viewport attributes unchanged. Result1FAIL3PASS12.35s,exit1:
WET_DIM_NEIGHBOR_WALL_GRID_CLEARANCE:P-702:
[('room-6-length','F7D'),('room-6-length','F7E')].
Receipt:scratch/wet-detail-dimension-context-red-20261026.xml.

## Root Repair And Stronger Download Check
Include wet_room_detail in _reflow_sheet_annotations' existing dimension-owner
reflow path;no new sizing formula,source movement,budget increase or waiver.
Exact captured4detail tests now4PASS11.49s,exit0. Related dimension/sanitary-name
controls7PASS4deselected14.81s,exit0;RuffPASS. Deselected tests not executed.
This is not a full regression result.

Original actual API test checked power/RCP but not wet-room numeric ink.
Added tests/helpers/report_wet_room_export.py and integrated its real downloaded
ZIP reader into test_phase28i_report_actual_complete_power_export. It proves
owned2dim_ids/room,source measurements/units/styles,actual1:25 and critical ink/
clipping/leader metrics. Historical bad ZIP still fails WET_EXPORT_ACTUAL_INK
P702 dimension_geometry_collision_count1,exit1. Initial standalone import-path
error was infrastructure,not RED;corrected repo test-package resolution without
substituting any core logic. Raw real RED:wet-dimension-download-reader-
historical-red-20261026.log. No native/geometry gate weakened.

## Current Actual API And Native Evidence
Fresh expanded protected-hallway API after repair1PASS166.06s,exit0,including
new P701-P704 download checks plus original A/E/circulation/source/DB checks.
SourceSHA4a3ad8fae02c9009b2240f5509af6e67a715d960304806c2839d636863068c80.
Export25e309ea-f40c-4aef-ae69-13eb70f3a76f;
ZIP4cbb5ba21d1062d879bdf8fa91c44422d1f52266196d1471cf26264fff1169ad.
1167runtime/dependency inputs verified unchanged before/after API/native:
scratch/wet-detail-dimension-api-freeze-20261026.json,
SHA75c9fd00f54a28f1a651b753a7897e3c356a487584b94af2fe98270cb960034a.
New actualZIP independent door/solid-fixture source sweep42pairs0conflicts,
exit0,not installation/accessibility/code certification.

AutoCAD open/AUDIT/save/reopen/plot44pages A9/E18/P15/S2 on EXACT downloaded ZIP.
Native genericPASS:all44drafting/physical-scale/sanitary/panel readers,errors[].
Native shared RCP21arc legsPASS,exit0. P702 image inspected:2200now right side
clear of source wall edges,unchanged1800/2200 values and1:25. Old native44RED
retained untouched;new evidence did not overwrite or relabel the bad export.
Current native root:scratch/acceptance-runs/wet-detail-dimension-expanded-api-
native-20261026. Readers:wet-detail-dimension-expanded-api-native-generic-
20261026.json and native-rcp JSON under scratch/. Raw pytest log/XML:
wet-detail-dimension-expanded-api-20261026.12font sessions verified released,
font file/registry unchanged. New44image hashes verified on publication.
Vault:Artifacts/2026-10-26 Wet Detail Dimensions - Actual API Native CAD Snapshot.

## Review Packet
### Task Identity
Phase28I;Artesia self-review;2026-10-26;canonical dirty worktree
D:/Linux_Work/SCAFFOLD_canvas_detail,HEAD299a94b. No unrelated revert/staging.
### Authority References
AGENTS;Goal attachment;28-SPEC/CONTEXT/28I-PLAN;STATE/ROADMAP;
SECOND_BRAIN_AGENT_OS;CAD_DOCUMENT_SKILL_ROUTING;AGENT_GRAPH_TOOLING;
CAD quality/Graphify skills;LIVE_ACCEPTANCE_TEST_PROTOCOL;REVIEW_PACKET_CONTRACT;
current dimension/sanitary RCAs. CodeGraph exact _reflow_sheet_annotations query
confirmed caller ownership;actual source and serialized geometry inspected.
### Acceptance Contract
R1 MUST preserve source endpoints/measurement/tags/walls/scale/font size.
R2 MUST clear dimension glyphs from walls/grid in all current wet-room details.
R3 MUST reject known bad downloads before native acceptance,no mock core logic.
R4 MUST retain whole regression/full Ref80/B1-B10/exact-SHA Cloud/live gates.
### Changed Files
discipline_dxf_package.py:one model-kind admission in existing dimension reflow.
test_phase28i_wet_dimension_context.py:exact-source serialized4view controls.
Actual sanitary DXF/contract fixtures captured byte-exact by scratch utility.
report_wet_room_export.py:new actualZIP reader;integration test invokes it.
RCA/authority/vault checkpoints:exact local scope/results,not release claims.
### Evidence Matrix
|Requirement|Evidence|Status|Gap|
|---|---|---|---|
|R1|Actual4view unit/source/DB readback and exact ZIP physical scale|LOCAL_ONLY|Full variation/old-run compatibility still required|
|R2|1RED3PASS ->4PASS;actual API/new44nativePASS|LOCAL_ONLY|All-case regression/Cloud not proven|
|R3|Historical bad ZIP remains RED;new actual downloaded P checksPASS|LOCAL_ONLY|Cloud job not run on exact SHA|
|R4|All original gates retained|NEEDS_EVIDENCE|Full regression/Ref80/B1-B10/Cloud/live|
### Verification Log
All commands in canonical worktree:pytest new unit4,selected native-owner
controls7;Ruff scoped;actual API expanded166.06s;source freeze --verify;
probe_current_cad_native.ps1 LOCAL_ONLY_API_DB_DOWNLOAD;generic/RCP readers;
independent source sweep;guarded native publication. Exit codes/results above.
No skip/xfail/core mocks/project-specific production branches or budget increase.
### Visual And Runtime Evidence
New44-page gallery and exact-source native records above. API/native are LOCAL,
not Cloud/UI/human editing/engineering installation approval. No new3D view.
### Known Risks
Native PASS is current expanded case only. Previous broad1292PASS13FAIL predates
targeted repairs;do not extrapolate a new aggregate result. Original pump/SLD/
reservation/variation failures,mutation coverage and legacy plot gaps remain.
### Unverified Items
Full API matrix/current whole regression,old-run hash compatibility,full Ref80,
bathroom B1-B10,new vertical profiles/sections/finishes/source-owned3D,exact-SHA
CI/Cloud/live remain OPEN. No push/deploy/Actions upload. Goal ACTIVE;human CAD
edit and business correctness remain DEFERRED,not PASS.

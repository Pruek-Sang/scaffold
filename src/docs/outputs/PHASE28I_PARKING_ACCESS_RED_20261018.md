# Phase28I - Parking Depicted-Vehicle Bound And UUID Entry RED

## Task Identity

2026-10-18, Artesia self-inspection. R16-A201-3 and existing Goal determinism,
protocol Phase3; Goal ACTIVE. Canonical worktree
D:/Linux_Work/SCAFFOLD_canvas_detail, codex/phase28-engineer-ready-cad,
dirty HEAD299a94b6693ba2fc1a2620d8b5be5b0708818763. Earlier production edits
preserved. No production repair, reviewer/subagent, push/deploy/Cloud mutation
or Actions upload. No selected vehicle or swept-path approval claimed.

## Authority References

AGENTS.md, active28-SPEC/CONTEXT/28I-PLAN, ROADMAP/STATE; Goal attachment
2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt. Original Obsidian
Artifacts/2026-10-16   Report issuse.md item2 vehicle entry, source-RCA opening
graph/parking pre-test contract and ROOT_CAUSE_PLAN. SECOND_BRAIN_AGENT_OS,
CAD_DOCUMENT_SKILL_ROUTING, graph index/tooling, LIVE_ACCEPTANCE_TEST_PROTOCOL
and REVIEW_PACKET_CONTRACT apply. Existing architectural/source/scale/ref
contracts remain unchanged; missing vehicle input cannot be a safety PASS.

## Acceptance Contract

1. MUST save/reopen actual ground-floor CAD from immutable recorded geometry
   and fresh real Brief/design/API source. Verify source room/car ownership,
   actual body geometry/containment, every source door threshold and arc width.
2. MUST require a necessary depicted-body width bound. Minimum caliper is read
   from actual preliminary car-body ink, not a selected vehicle dimension.
   Widest nominal aperture path through ALL rooms and modeled unwalled straight
   boundary gaps is an optimistic upper bound, not clear/swept/street access.
   Failure even under that generosity proves depiction/access inconsistency.
   Passing alone can never certify real vehicle access or parking dimensions.
3. MUST accept legitimate explicit open-boundary input rather than requiring
   every car entrance to be a door. Preserve source wall IDs and geometry; the
   isolated unit wall-removal variation is not a production change or approved
   street entrance. Unknown outside-room paths are optimistic, not invented roads.
4. MUST prove reader sensitivity to missing depicted body, changed actual arc
   width and moved-outside body on isolated output copies.
5. MUST preserve semantic exterior entry under UUID-only room renaming; normal
   source-order permutation must preserve all actual opening semantics.
   Actual producer is executed on unchanged names/types/positions/sizes. These
   are unit input variations, NOT claimed persisted API/UI invariance proof.
6. MUST bind source/DXF/readbacks/JUnit/exits/source hashes, independently reopen
   files and confirm exact-owned test cleanup. No core mocks or suppression.
7. NON_GOAL: selected vehicle envelope/doors/turning radius, clear frame/height,
   street/driveway/swept path, final native/scale/Cloud or full report closure.

## Root Cause And Dependency Map

derive_preliminary_openings builds room-to-room pedestrian topology using a
minimum-spanning forest and one entry_single_swing of default900mm. It does
not create a vehicle entry/path/profile. Parking is an entry-capable room, but
entry_room is the first eligible room after sorting random UUID strings.
Metadata identity therefore affects entrance semantics despite unchanged layout.

Actual original parking has an exterior pedestrian entry; fresh projects can
instead enter through Living and leave Parking only an interior900mm door.
Both still fail the optimistic width gate. No need to force one exact fresh
UUID/exterior-room outcome to reproduce the defect.

ArchitecturalDetailContributor draws a body rectangle/four circles by room
proportion, explicitly derived_preliminary/quantity_source=false. Its actual
depicted-body minimum caliper is1700mm; optimistic nominal opening bottleneck
is900mm. This is representation consistency, not validated dimensions of any
real vehicle. Frame clearances/turning/private-room restrictions could only
make this optimistic bound less favorable. No price/BOQ quantity derives from it.

### UUID-Only Producer Evidence

The same actual recorded RoomLayout geometry/name/type inputs receive two
bijective UUID assignments. First actual exterior entry: Living Room, wall1,
offset1.55m,width0.9m. Second: Parking,wall2,offset2.3m,width0.9m. All non-ID
inputs are identical, including floor ID. The entrance changes because metadata
sort chooses the target. This test does not decide which room is appropriate:
road/frontage/vehicle and pedestrian design intent must govern that decision.
Source-order reversal with the same IDs preserves all opening semantics.

### Why Previous Green Tests Missed It

tests/test_opening_layout.py uses stable uuid5(FLOOR_ID,name), tests adjacency,
pedestrian connectivity and joinery integrity, and has no parking/vehicle or
UUID-renaming case. Its31PASS are useful bounded controls, not evidence of
vehicle access or cross-project semantic determinism. Newly added tests must
remain separate rather than relabeling those old checks as full acceptance.

## Changed Files

| File | Scope |
|---|---|
|tests/helpers/report_parking_access.py|Actual car/door geometry, optimistic NetworkX width bound and real producer identity variations|
|tests/services/test_phase28i_report_parking_access.py|2actual parking audits,3altered-output controls,1explicit open-boundary input control,2identity/order cases|
|tests/integration/test_phase28h_design_run_roundtrip.py|2fresh actual API/design/CAD source-bound cases|
|scratch/run_phase28i_sanitary_baseline.py|parking family; previous targets/default retained|
|scratch/audit_phase28i_parking_baseline.py|Independent threshold-graph/DXF/input/identity/cleanup receipt and diagnostic raster|
|RCA/coverage/phase/Goal/Obsidian|New partial vehicle-width and identity RED with physical boundaries preserved|

No production opening generator, geometry, vehicle recipe, dimensions or schema
was repaired. Do not force a3000mm opening or shrink car artwork to pass.

## Evidence Matrix

| Requirement | Actual evidence | Status | Remaining gap |
|---|---|---|---|
|1|Actual source/CAD body plus exact complete source door inventory/threshold/arc parity|BOUNDED_CONTROL|Not all wall/frame/native/glyph predicates|
|2|1unit+1API width RED: actual1700mm depicted body versus900mm optimistic aperture bottleneck|ASSERTION_RED|No vehicle-source or route repair|
|3|Actual unit source wall removal/open straight boundary accepted; exact isolated input diff audited|BOUNDED_CONTROL|Not selected street access/approved open-front design|
|4|3actual-output reader corruption controls pass|BOUNDED_CONTROL|Not every malformed geometry case|
|5|UUID-only entry1unit RED; source-order semantic control passes|ASSERTION_RED / BOUNDED_CONTROL|Persisted API/UI repetition and all semantic identities remain unproven|
|6|1013source hashes unchanged;8actual DXFs reopened;6owned projects absent|EVIDENCE_BOUND|Not complete CAD export/full regression/Cloud|
|7|Explicit remaining physical/native/Cloud criteria|OPEN|No construction/LOD350/Goal PASS|

## Verification Log

Cwd canonical worktree; Python scratch/tooling/phase28i-checks/Scripts/python.exe
-X utf8; owned real PostgreSQL55439/scaffold_report_red_20261016. No core mocks,
skip/xfail, swallowed error or production project-specific special case.

1. Initial runner --family parking --output scratch/report-parking-baseline-20261018:
   unit2FAIL5PASS5.70s/API1FAIL1PASS15.32s,0errors/skips, exits1/1.
   Genuine width/identity assertions; complete original evidence preserved.
2. Self-review added modeled unwalled-boundary support and explicit open-input
   positive control so a valid source open bay is not rejected by door-only
   reader assumptions. scratch/report-parking-open-boundary-proof-20261018:
   unit3FAIL5PASS6.75s/API1FAIL1PASS14.89s. Extra unit FAIL was JSON serialization
   of actual removed wall UUID after its geometry assertions passed, NOT an
   engineering failure. Corrected only evidence serialization; log retained.
3. Definitive --family parking --output scratch/report-parking-canonical-proof-20261018:
   unit2FAIL6PASS5.07s/API1FAIL1PASS14.55s,0errors/skips, exits1/1.
   Before/after1013source hashes unchanged, manifestSHA256
   95d96fa53cd1209dc3f36714de35ecdfef104706ec3d8c5c78303d478269c804.
4. Existing actual opening suite rerun twice,31PASS0.73s and31PASS0.75s, exits0,
   no errors/skips; latest scratch/parking-opening-controls-proof-20261018.log/xml.
   Producer/test file unchanged across reader/evidence-only additions. These
   controls do not cover width/UUID predicates and are not full regression.
5. Independent auditor --base scratch/report-parking-canonical-proof-20261018
   --opening-controls-exit0: exit0;8actual saved DXFs reopened, two identity
   readbacks reproduced, threshold-subgraph reachability independently confirms
   width failure and explicit open-boundary control. Exact unit source diff is
   one declared wall removal only;6owned projects across3runs absent.
6. Ruff helper/unit/API/runner/auditor exit0; no complete repo-suite PASS claim.
7. Canonical5entry checkpoints and Goal attachment synchronized. Original vault
   before121962bytes/SHA256
   25ea5935bdc89d0816f241da0e476be3d9ae9b599795ba5d75e997483ece3c4c;
   after126838bytes/SHA256
   e36a7b84a306dd313bd7329f55e0549d1d2dd6b376c7529fc284c46f5112ffe5.
   Entire original-byte prefix verified unchanged after append.

## Visual And Runtime Evidence

Viewed actual API partial floor crop
scratch/report-parking-canonical-proof-20261018/actual-api-parking.png.
The depicted car is enclosed by parking walls, with a pedestrian side door and
no wide vehicle aperture. This is actual newly generated source-bound component
ink, not the missing/old full house download or native paper evidence. Pixel
check proves nonblank only. Original source/floor/DXF/readback/JUnit/traceback/
receipt files remain local; no canonical Latest CAD Snapshot replaced.
Actions uploads0, no live/UI/Cloud/deploy acceptance claim.

## Known Risks And Unverified Items

R16-A201-3 PARTIAL_RED. Actual selected vehicle/maneuvering envelope, clear door
frame/height, street/plot/access relation, driveway grade/turning/swept path and
side pedestrian-door conflict remain OPEN. Optimistic outside-room graph edges
are not invented physical driveways. Input UUID invariance is not all run/Cloud
determinism proof. Existing full/native CAD/scale/detail, historical sanitary hash,
document/business truth, all36baseline, production repair/full regression and
exact-SHA CI/Cloud remain OPEN. Human actual CAD edit DEFERRED. Keep stage gates;
no production repair before baseline gate or explicit user sequencing change.

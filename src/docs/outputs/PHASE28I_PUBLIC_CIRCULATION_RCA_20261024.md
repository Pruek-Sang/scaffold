# Phase28I Public Circulation And Private Transit RCA - 2026-10-24

Goal ACTIVE,Artesia self-review. This work retains full CAD/source/scale/Ref80/
native/CI/Cloud scope. Previous three actual CAD exports pass but architectural
design constraints remain unproven and failing;do not equate them with closure.

## Root And Actual Evidence Before Repair

Actual persisted API3FAIL22.67s,exit1 for Utility/Bedroom/Bathroom access:
scratch/public-circulation-api-red-20261024.log/.xml. This is current generation,
not only old fixture failure. Recorded16Oct geometry independently has Utility
adjacent only to Bathroom1;Bedroom3 and Bathroom2 only adjacent to Bedroom1.
The upper public hallway touches Bedroom1/2,not the other private targets.
No opening-only repair can add nonexistent public adjacency. Original recorded
fixture/source bytes and the3design assertions remain unchanged/enabled.

layout_engine.generate_layout packs wet/dry columns and only invokes
bounded_room_layout.place_fixed_rooms if hard bounds overflow. That CP-SAT model
constrains size/nonoverlap,not public accessibility. opening_layout derives a
minimum spanning door graph over actual facing walls;circulation priority cannot
create a missing corridor. Reflow must be source-owned and preserve fixed user
geometry;do not bridge wall gaps,borrow a private room or invent circulation ink.

Separate correctness defect:opening_layout.evaluate_circulation_connections
checks connectedness alone. dxf_generator._floor_circulation_evidence and
api/canvas.py report that as circulation complete. Actual recorded1F/2F source
tests prove false-complete2FAIL6.34s,exit1:
scratch/public-circulation-evidence-red-20261024.log/.xml.

## Acceptance And Ordered Repair

1. Preserve structural connectedness counts,add independent public door-graph
   reachability. Ground root is an actual exterior doorway;upper roots are
   actual hall/corridor/landing source Rooms. A target may be private,but other
   private Rooms cannot be transit. Missing/foreign roots must not mean PASS.
2. CAD manifest and Canvas status must not say complete when public access is
   incomplete;include exact blocked source IDs and scope=door graph,not physical
   clearance/stair approach certification. Both consumers share one evaluator.
3. Original3actual access failures remain until layout/public circulation source
   and actual openings provide valid routes. Guard/evidence repair alone does
   NOT satisfy layout task. Source-backed corridor geometry/packing/door policy
   must be designed next;stair landing approach FS-G remains distinct.
4. Positive controls must include valid real-source public connections;negative
   controls include unknown endpoints,missing root and private transit. No
   altered historical geometry/skip/xfail or weakened assertions.
5. Re-run relevant tests and real API,then full CAD/native/Cloud original gates.

Authority:AGENTS/28I plan/Goal,PHASE28I_REPORT_SOURCE_RCA_20261016.md circulation
and physical stair approach sections,FULL_SUITE_RCA_20261021.md FS-D/FS-G.
No new dependency/migration,3rd-party runtime code or engineer approval claimed.

## Floor Identity Validation RED Before Follow-Up Repair

New controls scratch/public-circulation-controls-red-20261024.log/.xml:
5FAIL11PASS3.32s,exit1. evaluate_public_circulation_connections only excluded
bool and values below1:1.5/NaN/Infinity were silently treated as upper floors;
string/None raised TypeError instead of the source diagnostic. Require an
actual positive int before choosing ground/upper roots. This is validation,
not permission to derive a missing floor,root or public corridor. Positive
controls derive actual openings from RoomLayout geometry on ground and upper
floors and preserve inputs/order-independent results. Unknown endpoint and
missing-root controls remain enabled.

Frontend transport RED: npm run type-check exit2,6diagnostics in
scratch/public-circulation-frontend-types-red-20261024.log. Both API transport
and Canvas floor types omit needs_data and the new public-access fields. Keep
the additive fields optional for compatibility with older payloads;current API
always populates them. This is a typed transport check,not UI/live acceptance.

## Full Export Test Contract Error - Not A Product RED

scratch/public-circulation-three-case-regression-20261024.log/.xml records
3FAIL306.07s,exit1:KeyError at result.metadata.circulation. The new independent
ZIP manifest reader passed all3downloads,but this assertion assumed mode_2
metadata on per_floor ZIP generation. dxf_generator per_floor metadata3283+
does not promise that field;the actual circulation contract is
manifest.floors[].circulation3033. Correct the test to compare that independently
verified manifest with the same persisted-run Canvas API response. No product
change,no missing-key default,no removed source assertions. Original full Power/
RCP checks did NOT execute in this failed cohort and must run again. Keep all
first-cohort logs/artifacts immutable;this is not engineering regression proof.

## Source Layout Repair Still Required - Dependency Contract

The evidence guard is not completion of R16-A201-2/R16-A202-1 or FS-G.
Next coupled owners,not renderer-only fixes:

- room_program.build_residential_room_program and layout_engine.generate_layout:
  distinguish frozen preliminary program from persisted/confirmed boundaries;
  invoke accessibility-constrained placement when access fails even if the
  existing packing already fits hard bounds. Never repack
  generate_layout_from_boundaries or alter historical snapshots.
- bounded_room_layout.place_fixed_rooms:retain fixed dimensions,site/shaft
  exclusions,precision,deterministic seed and existing finite search budget.
  Represent valid facing-wall aperture overlap and public-room connectivity,
  not only a graph edge without matching physical room boundaries. Private
  targets may be endpoints,never mandatory transit for other required rooms.
  If a real corridor/profile is needed,it must be versioned source geometry
  before calculator/snapshot/materialization;no gap-fill polygon in CAD.
- opening_layout.derive_preliminary_openings:choose actual accessible doorway
  edges after valid geometry,retain source wall IDs,width/edge clearance and
  opening collision checks. A minimum spanning tree over every adjacency is
  insufficient. No exterior doorway invented on upper floors.
- Physical stair approach remains separate:actual floor_access landing contact
  with source public circulation at its own elevation and sourced clear width;
  door-graph complete must never certify that contact,wall opening or clearance.
- Revalidate actual API Utility/Bedroom/Bathroom access and landing tests,source
  counts/dimensions/room-light locks,protected geometry,determinism,all3full CAD
  exports,then full regression/native/exact-SHA CI/Cloud/live. If fixed source
  constraints are infeasible,report that result;do not shrink rooms silently,
  increase solver budgets or hide a blocked room to obtain PASS.

Current hypothesis is missing source placement/access constraints;no claim that
the existing hallway profile can fit every requested program. Feasibility must
be proved by actual source-constrained solving and exported geometry readback.

## Local Verification Checkpoint

| Evidence | Actual result | Scope |
|---|---|---|
|public-circulation-evidence-red-20261024|2FAIL6.34s,exit1|Immutable recorded geometry false-complete before repair|
|public-circulation-canvas-red-20261024|1FAIL13.02s,exit1|Actual persisted-run Canvas false-complete before repair|
|public-circulation-controls-red-20261024|5FAIL11PASS3.32s,exit1|Invalid floor identity validation|
|public-circulation-controls-green-20261024|47PASS2.78s,exit0|Includes existing opening tests;not additional to89|
|public-circulation-regression-20261024|89PASS4.96s,exit0|Opening/layout/program/Canvas schema/public graph|
|public-circulation-canvas-green-20261024|1PASS10.35s,exit0|Real API and independent NetworkX source graph|
|public-circulation-all-calculators-20261024|603PASS3FAIL6setupERROR8.83s,exit1|Original access failures/legacy stair adapter remain|
|public-circulation-frontend-full-20261024|167PASS27.38s,exit0|Frontend unit suite,not live UI|
|public-circulation-frontend-types-green-20261024|exit0|TypeScript transport contract|
|public-circulation-frontend-lint-20261024|exit0|ESLint|
|public-circulation-frontend-build-20261024|exit0|Production build,not deployment|

Tests use real calculator/generator functions and actual API/PostgreSQL for
integration;no new core mocks,suppression or project-ID special cases. Existing
frontend unit shims remain unit-only and are not live acceptance evidence.
Independent downloaded ZIP reader uses NetworkX from actual source dictionaries,
not the production evaluator. Original first-cohort3FAIL retained separately.
Fresh corrected full3export confirmation3PASS324.19s,exit0,0errors/skips:
scratch/public-circulation-three-case-confirm-20261024.log/.xml. Actual Brief/
Run/Generate/Download,DB byte equality,independent ZIP/Canvas door-graph parity,
CAD truth/Power/RCP ink checks all execute. Original actual access API remains
3FAIL1PASS20.42s,0errors/skips,3deselected:
scratch/public-circulation-current-api-20261024.log/.xml. Public status passes;
Utility/Bedroom/Bathroom access still fails. No layout success inferred.

Fresh source/export receipt directories under
scratch/public-circulation-three-case-confirm-20261024:

|Case directory|ZIP bytes|SHA256|
|---|---|---|
|test_phase28i_report_actual_co0|530326|c48d1e1ee8621556f839b9cd51a355bf6982e52803c7b26ac051d473b8731280|
|test_phase28i_report_actual_co1|703309|ad493cb1f242c11c15b4ab996ad12bd0d867da8839c91cb21d9404988f29acab|
|test_phase28i_report_actual_co2|542472|8efadc64a7cc5691c6d1eb0c917123d357ac94047da024ebaeaf9dfdb863b0b4|

Each contains actual source-input/source-readback,package.zip,circulation-readback,
cad-truth,power-sheets-readback,rcp-curves-readback. All current manifests honestly
say incomplete:default1F Bedroom2 blocked;report2F Utility/Parking then Bathroom2/
Bedroom2 blocked;canonical1F Bathroom1/Dining/Utility/Kitchen blocked. Fresh names
differ from historical recorded fixture;no special-case name/UUID repair allowed.

Independent read-only cleanup:11captured owned project IDs absent in projects/
design_runs/project_specs/floors/rooms. scratch/public-circulation-cleanup-final-
20261024.log,exit0. Earlier check connection-refused and wrong assumed buildings
table errors preserved in separate logs. pg_ctl/process/listener checks proved
only owned local cluster55439 stopped;restarted that same cluster hidden with
same explicit host/port. Cause of stop unproven,not a Neon/Cloud diagnosis.
Terminal current API log/JUnit verified after session handle disappeared;no
second API rerun solely due handle loss. No production/remote DB touched.

## Self-Review Packet

### Task Identity

Artesia,Phase28I,2026-10-24,canonical dirty worktree
D:/Linux_Work/SCAFFOLD_canvas_detail. Scoped evidence correction,not full Goal.

### Authority References

AGENTS.md;28-SPEC/28-CONTEXT/28I-PLAN;ROADMAP/STATE;Goal attachment;
SECOND_BRAIN_AGENT_OS;AGENT_GRAPH_TOOLING;CAD_DOCUMENT_SKILL_ROUTING;
LIVE_ACCEPTANCE_TEST_PROTOCOL;REVIEW_PACKET_CONTRACT;original vault report
A201/A202;REPORT_SOURCE_RCA_20261016;FULL_SUITE_RCA_20261021 FS-D/FS-G.
Canonical CAD skill re-read. No external reviewer under current user override.

### Acceptance Contract

PC1 MUST no false-complete public door-graph verdict,exact blocked source IDs.
PC2 MUST preserve source geometry,engineering values and structural counts.
PC3 MUST same actual source/Canvas/downloaded manifest verdict and scope.
PC4 MUST actual room/landing access repair plus full original acceptance before
Goal closure. Current evidence-only repair does not complete PC4.

### Changed Files

opening_layout:new shared evaluator/positive-int validation;dxf_generator:
manifest consumer;api/canvas and schemas/canvas:source status/blocked IDs;
frontend scaffoldApi/types:compatible transport declarations. Tests:recorded
source and positive/negative controls,actual API status/full download checks,
independent public_circulation_export reader,frontend compile-time contract.
No physical source layout/door/route/calculator values changed in this repair.

### Evidence Matrix

|Requirement|Level|Verification|Status|Gap|
|---|---|---|---|---|
|PC1|MUST|Real source RED then89selected/actual Canvas1PASS|PASS locally|Native/Cloud not proved|
|PC2|MUST|Geometry input immutability controls;no source-layout edits|PASS locally|Full regression still red|
|PC3|MUST|Fresh3full exports324.19s:independent source/ZIP/actual Canvas|PASS locally|Native/Cloud remain|
|PC4|MUST|Original actual3access/whole calculator results|FAIL|Layout/stair approach and full gates OPEN|

### Verification Log

Durable scratch log/JUnit basenames in table above. Commands use owned local
PostgreSQL55439 for API;pure unit suite uses SCAFFOLD_SKIP_DB_SEED=1. Real exit
codes preserved;no revised log/error overwrites. Ruff changed backend files PASS.

### Visual And Runtime Evidence

Current work checks actual source/Canvas API/downloaded CAD metadata. No new
native plot/screenshot/browser live proof or image-gallery replacement claimed.
Scope door_graph_not_physical_clearance explicitly excludes physical approval.

### Known Risks

Room packing still lacks public access constraints. Missing public roots mean
needs_data,not complete. Upper roots are source public Rooms,not proof of actual
stair approach. Historical6stair fixtures stop before stair assertions. Original
snapshot preserved;new runs may select different semantic blocked room names.

### Unverified Items

Actual repaired circulation geometry,landing approach,full zero-regression,
per-sheet Ref80,native roundtrip,exact-SHA CI/Cloud/live remain required.
No push/deploy/Actions uploads;human CAD editing/business correctness DEFERRED.
Review disposition LOCAL_EVIDENCE_FIX_CHECKED,full Goal/release NOT COMPLETE.

## Vault And Continuation Receipt

Appended original vault report only after backup and SHA verification. All
240332old bytes preserved exactly;new242868bytes SHA256
da09bbf9eff24fae5fbd89cbd897e75579f9ea7cc81c62c2f1fc0a5aaf571d43.
Backup:scratch/vault-report-pre-public-circulation-20261024.md. Current source
input freeze:scratch/public-circulation-input-freeze-20261024.json;named product/
tests/installed dependency inventory only,not complete dirty-tree/runtime or
Cloud closure. Refresh canonical CodeGraph/docs graph/Graphify/agent BM25 after
this final document edit and verify source freshness. Never product RAG/DB sync.
Next actual source-layout/access repair remains the task,not more status-only
acceptance. Full Goal stays ACTIVE and no missing proof becomes PASS.

## Placement Source RCA Before Implementation - Follow-Up

Previous goal turn was progress:truthful actual source/Canvas/ZIP evidence plus
new controls;it did not repair access. Current real API original3FAIL retained.
residential_site_program.select_site_room_program.fit accepts any bounded layout,
layout_engine.generate_layout invokes fixed-room solving only on overflow,and
bounded_room_layout.place_fixed_rooms models only rectangles/nonoverlap/wet bias.
opening_layout.derive_preliminary_openings chooses a global spanning forest,
which may use a private room as a bridge even when a public alternative exists.
These are coupled source owners;no renderer rewrite can repair them safely.

Before production change new unit tests must call the actual current profile/
layout/opening functions and independently inspect their actual door graph,not
fail only because an invented new parameter/symbol is absent. Test1/2floors and
all3variants with source dimensions/shaft reservations and finite site bounds.
Geometry/private-access tests must fail genuinely on the unchanged engine.

Implementation contract:source profile selection must prove public room graph
connectivity plus a real facing-wall doorway for every private endpoint before
accepting a profile. Keep actual fixed dimensions/obstacles/precision and existing
solver budgets. Geometric infeasibility may activate only existing disclosed
default profiles;timeouts/invalid source must not mean infeasible or compact.
Select public-public door edges before private attachments so a private shortcut
cannot consume the spanning tree. Preserve every real opening/wall association.
This batch does not certify stair landing approach:current full shaft reservation
and floor-access positions require a separate coupled stair/source-surface repair.

Actual6packing tests RED5.64s precede placement implementation. Initial CP-SAT
contact/tree model5FAIL1PASS12.52s within unchanged limits;explicit pairwise
separation propagation and actual-coordinate hints reduce it to2FAIL4PASS2.88s,
without increasing budget or treating UNKNOWN as INFEASIBLE.
scratch/probe_public_room_packing.py reads real failed generator frames:remaining
Bathroom/Utility overlap0.9m and Kitchen/Dining overlap1.0m lose actual doors.
_fit_opening_position compares binary-float differences strictly;minimum width
also compares raw overlap-.2 against.7. Door width is later rounded to nearest
mm,which can exceed available aperture. Add true source-position threshold/
clearance controls before repairing numeric comparison and safe derived-width
quantization. Do not lower the actual.7m width or.1m edge-clearance rules.

Follow-up:4numeric aperture cases FAIL/1under-threshold control PASS2.37s precede
float-safe comparisons and derived-door width floor-to-mm. Minimum.7m and edge
.1m retained;1e-9m is binary-float comparison tolerance,not a design relaxation.
42new/existing opening tests PASS2.74s. Actual persisted API now4PASS22.89s:
original Utility/Bedroom/Bathroom access plus independent Canvas/source graph.
No physical stair-approach/native/full export success inferred.

Broader106selected tests102PASS4FAIL6.74s:four old compact-profile tests lock
profiles selected by rectangle fit only. New required door adjacency makes those
old feasibility premises false. Actual same source calls prove5.85m now needs
existing residential_compact_narrow_v1,6.85m needs residential_compact_v1,and
8.85m retains unchanged original program. No timeout classified as infeasible.
Before changing tests:retain6.85m as explicit negative public-access feasibility
control with allow_compact=False,retain original-profile identity control on
the independently proven8.85m envelope,and assert exact narrow-profile values
plus unchanged explicit overrides/source counts/parking. Do not replace exact
assertions with a set of acceptable profile names. Selection disclosure must
state dimensions/public door access,not hide why default dimensions changed.

Actual complete CAD export2PASS1FAIL314.66s,exit1,under unchanged1120input freeze
518d3afde1f26b0df2b4b1cf648d7498307a18f2075031f3dd7e917326ed7a55.
Report2floor E202 fails _power_overview_catalog coverage for actual roomless
stair switch at4175/3835mm. _electrical_contract derives floor_bounds from
_floor_room_bounds only. New correct room layout no longer extends around that
landing,so room-only crops omit actual source equipment. This is a contract
extent defect exposed by reflow,not permission to move the switch or weaken
full-symbol coverage. Include all actual power-device source coordinates in
coordination extent before existing context/crop/density rules. Retain light/SLD
scope filtering,source floor,physical1:50 and real symbol guards. Add unit RED
using pared actual failed API composition and real ElectricalContributor ink;
full source/download/native stages remain required after repair.

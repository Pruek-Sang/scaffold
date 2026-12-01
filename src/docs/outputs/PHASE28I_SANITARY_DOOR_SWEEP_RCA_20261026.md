# Sanitary Fixture And Door Sweep RCA

Status: CALCULATOR_PLACEMENT_IMPLEMENTED; API_EXPORT_FAIL. Goal remains active.
Parent:PHASE28I_WET_ROOM_DIMENSION_RCA_20261025.md and bathroom B2/BC10.

## Observed Evidence

Native P703 shows the bathroom door swing through its WC. Actual downloaded
source reused by the local frozen replay;no user geometry or images modified.
ZIP SHA256:d0790fe21e6745ecf0a22d944be222fa69970be10d472e523abf4a38c3234db3.
Read-only actual exported DXF/source audit:
scratch/audit_phase28i_actual_door_fixture_sweep.py,
scratch/actual-door-fixture-contour-red-20261026.json,exit1.
42same-floor door/solid-fixture pairs checked;one interference.
Floor2 room88094382-06a9-40ce-8531-ef64137f6ee6,door95d363e3-da44-4b72-b280-e75e3c448a5e,
fixtureFX-88094382-06a9-40ce-8531-ef64137f6ee6-water_closet-06.
Actual source ARC center(3875,8485)mm,radius900mm,CCW90..180deg.
WC center(3443,9463)mm,preliminary500x700mm profile.
Door sector intersects footprint72583.03mm2 AND actual closed bowl/cistern
contours55666.07mm2. Thus not merely a conservative bounding-box false positive.
Arc sampling<=0.25deg (<0.003mm chord sagitta at R900),actual contour flattening
0.01mm. These are model interference checks,not installation/code certification.
Profile is preliminary;actual manufacturer shape and installation clearances
remain unverified. Floor drains/shower trays excluded from solid-body cohort;
do not infer accessibility/service clearance acceptance from their exclusion.

## Root Data Flow And Exact Owners

1. calculators/orchestrator.py add_fixture inside sanitary calculation assigns
   type/count/units and room ownership,not a door-aware spatial placement.
2. generators/sanitary_route_model.py _normalise_fixtures calls
   _fixture_point_for_index when coordinates absent. WC=(.76,.74),LAV=(.28,.72),
   shower=(.76,.24) of room. It validates center inside room,not footprint/sweep.
3. mep_materializer.py _materialize_mep_results constructs GeneratorInput from
   room payload/calculations/ledger WITHOUT walls/openings. It builds the route
   model and persists its coordinates to PlumbingFixturePlacement.
4. exports/house ledger reload these actual persisted values;dxf mapper and
   PIPE share that source. Renderer correctly draws the collision;moving a
   CAD-only symbol would introduce source/document disagreement.
5. mep_design_basis freezes architecture as electrical_spatial_source only;
   sanitary placement needs a deliberate same-snapshot spatial contract,not
   an unversioned dependency on a field named electrical or fresh DB reads.
CodeGraph context build_sanitary_route_model confirms persistence,mapper,
PIPE/schedule/drawing-model callers;direct source inspected for all above.

## Required Repair And Acceptance

- S1 Freeze room/wall/opening/swing/fixture-profile source for sanitary planning
  under selected spec/run identity. Explicit units/status,hash and provenance.
- S2 Deterministic preliminary placement uses actual contained footprints,
  selected solid-body profile and all relevant inward/outward door sweeps,
  including doors stored on neighboring room. No project-specific ID handling.
- S3 Preserve confirmed/user/engineer coordinates and opening geometry. If no
  feasible arrangement exists,return named NEEDS_ENGINEER_INPUT/clarification
  before persistence/export;do not move a locked door,shrink fixtures or hide one.
- S4 Recalculate routes,hashes,persisted fixtures,Canvas/CAD/PIPE/schedules from
  one source;no CAD-only shift and no independent room-relative fallback.
- S5 Real RED first:actual captured source plus rotated/reflected room,hinge/
  swing variants,near-tangent positive/negative controls,neighbor-hosted door,
  immutable source/IDs/quantities and deterministic reordering controls.
- S6 Actual DB/API Generate/Download,independent contour/sweep audit and native
  image proof must show no collision and exact scale/readable names. Strict
  whole regression/CI/exact-SHA Cloud/live remain required before acceptance.

Old native generic/scale PASS does NOT establish source interference freedom.
Current audit has no core mocks/skips or source edits. Existing state remains
unfixed;this document is RCA/RED evidence,not an implemented planner.

## S1 Geometry Basis Repair And Self-Review

Changed mep_design_basis.build_mep_design_basis after real snapshot5RED:
S1_SANITARY_SPATIAL_SOURCE_MISSING / S1_SANITARY_DOOR_NOT_FROZEN.
New additive sanitary_spatial_source schema scaffold.sanitary_spatial_source/1
freezes actual project/spec identity,coordinate_units=m,source schema and exact
floors/rooms/boundaries/walls/openings from architecture_geometry. Nested
millimetre joinery profiles retain their own explicit units;not converted or
mislabelled as metre-valued coordinates. Deep copies prevent alias mutation
between runtime snapshot,electrical basis and sanitary basis. Missing frozen
project/spec owner rejects. The common architecture extractor still validates
all row lists;no new DB query or geometry rewriting.

Actual recorded input fixture hash pinned in new unit test. Mutations check
door width/position/hinge/direction,hash effects,JSON transport,run-only identity
stability and missing owners. No core mocks/skips/source fixture edits.
Receipts:sanitary-spatial-basis-red-20261026.xml5FAIL;initial related66PASS4.78s;
calculator/route107PASS6.48s;final local110PASS5.54s,exit0,0errors/skips.
Ruff check of changed basis/test passed before final3controls;rerun at closure.

|Contract|Current evidence|Status|
|---|---|---|
|S1 frozen geometry/identity/hash isolation|Actual source mutations and110local tests|LOCAL_GEOMETRY_PART_COMPLETE|
|S1 selected fixture profile/policy and planner consumption|Not yet wired into placement|OPEN|
|S2-S4 deterministic collision-free placement/locks/routes/persistence|Existing actual contour collision retained|FAIL_NOT_FIXED|
|S5 complete rotation/hinge/tangent/neighbor and actual DB cohort|Current controls cover geometry basis only|OPEN|
|S6 new API/native/CI/exact-SHA Cloud/live|No run after this basis change|NEEDS_EVIDENCE|

Adding sanitary spatial dependency changes newly reconstructed design-basis
hashes. Old persisted run/export compatibility must be explicitly exercised;
do not alter old receipts or call the previous API6/native44 current proof.
Full original Goal/Ref80/exact-scale/value/bathroom B1-B10 unchanged.
No deployment,Actions upload,remote DB,product RAG mutation or external review.
Self-review verdict:NEEDS_EVIDENCE,not end-to-end acceptance.

## S2 Implementation Contract Before Production Changes

Calculator owns new preliminary fixture positions when sanitary spatial source
exists. Use installed OR-Tools CP-SAT for bounded deterministic rectangle
packing,Shapely actual source room containment and door sweep filtering.
Freeze versioned preliminary footprint/anchor/grid/search policy in sanitary
effective rules. Candidate grid50mm is a disclosed search resolution,not a
regulatory clearance. Require proven OPTIMAL within finite deterministic/wall
limits;no result is NEEDS_ENGINEER_INPUT,not proof that real room is impossible.
Prevent solid WC/basin/sink footprints intersecting any same-floor door sweep.
Shower tray/floor drain are explicitly walkable source surfaces,not solid-body
obstacles;this does NOT establish service/accessibility clearances. Nonoverlap
packing includes shower tray;floor drain may be placed in wet surface.
Existing explicit coordinates are single immutable candidates,not auto-moved.
No renderer-only shifts or fixture resizing. Preserve counts/unit loads and
recompute routes downstream from emitted calculator coordinates.

Actual recorded RuntimeHouseSpec converted via its real to_calculator_payload
reproduces S2_CALCULATOR_FIXTURE_POSITIONS_MISSING. Initial direct snapshot call
failed on provenance-wrapped occupants and was corrected using the real parser;
it is not product RED. Receipts:sanitary-calculator-placement-actual-red XML.

## S2 Calculator Implementation / Actual API In Progress

New calculators/sanitary_placement.py uses OR-Tools CP-SAT and Shapely to emit
calculator-owned coordinates from frozen boundaries/walls/openings. Effective
sanitary placement_policy freezes preliminary footprint/anchor/grid/finite
search parameters. design_runs passes sanitary_spatial_source to calculator;
_calc_sanitary emits those positions,so downstream materializer/routes consume
the same positions instead of independently invoking room-relative fallback.
Shared footprint resolution moved without value changes from renderer package
to services/sanitary_fixture_profile.py;existing renderer imports re-export
the public profile API. This removes an actual circular import encountered
when design basis imported the domain placement module. First collection ERROR
retained;not a product RED or PASS.

Solver candidate table initially produced UNKNOWN within unchanged limits.
Replaced redundant7-column Element encoding by two-coordinate allowed-table
and explicit displacement objective. It then reported INFEASIBLE on both real
inputs. Read-only trace and independent rectangle enumeration proved a valid
candidate packing,refuting the geometric-infeasibility hypothesis. No negative
test waiver was adopted and both positive tests remain enabled.

Installed OR-Tools9.12.4544 parse_linear_expression(expr,negate=True) negates
coefficients but not an affine constant offset. Minimal local inspection of
add_abs_equality(a,x-50) produced max(x-50,-x-50),not abs(x-50). Avoided upstream
defect using explicit bounded delta==x-desired,then Abs(delta) with zero offset.
No library monkeypatch/version change or larger search budget. Actual2source
testsPASS11.46s including repeated deterministic output. Read-only diagnostic
receipts:sanitary-packing-independent-diagnostic and model-diagnostic JSON.

Actual expanded source copied byte-exact into test fixture
phase28i_expanded_sanitary_source_20261025.json (SHA308fd51a230aee7424b347b6261fbf67abefa5de513f1127fa3a4fd59a64bd7b).
No manufactured fixture layout. Real RuntimeHouseSpec parser used;an incomplete
basis-only reconstruction failed validation and was replaced by actual complete
source.spec_json,not guessed mandatory values. Expanded13fixtures retained;
independent quarter-circle/box oracle confirms original WC interference>0.07m2,
new source WC overlap<=1e-12m2 at unchanged500x700mm footprint and unchanged door.
Final solved geometry rechecked for room containment,solid-door collision and
fixture nonoverlap before returning coordinates. Wall thickness must be positive.
Floor drains remain on wet surfaces;no service/accessibility approval claimed.

Related calculator/route/source suite112PASS17.25s,exit0,0errors/skips. Scoped
RuffPASS. S2 positive samples are NOT complete rotation/tangent/protected-source
acceptance. Explicit existing-coordinate and supplied-dimension preservation,
full schema corruption and all S5mutations still require dedicated controls.

Actual local DB/API expanded test running under runtime freeze:
scratch/sanitary-placement-expanded-api-freeze-20261026.json,
scratch/sanitary-placement-expanded-api-20261026.log/xml.
Do not infer API,downloaded contour-sweep or native success until terminal.
No push/deploy/Cloud/Actions upload. Full Goal remains ACTIVE.

## Actual API Terminal Result / Scope Correction

Actual expanded API attempts1/2 were infrastructure ERROR:PostgreSQL local
55439 refused connection,not product RED. Confirmed no listener/process before
starting only isolated test cluster. First pg_ctl start omitted old -p option
and used5432;smart-stopped only that owned cluster and restarted with explicit
-h127.0.0.1 -p55439. Logs retained:sanitary-placement-postgres-20261026.log.
No Neon/Supabase/remote DB mutation,cluster reset or test suppression.

Correct-port API attempt ran58.52s and returned1FAIL,exit1. Actual design run
calculation/persistence and source readback completed. Generate returned400:
E400001:72c84867-e63c-5e0d-b058-ad5a95521cc1 has no collision-free paper-space
callout rail. Download/scale/native/artifact assertions NOT EXECUTED.
Full traceback:scratch/sanitary-placement-expanded-api-portfixed-20261026.log/xml.
Freeze1161runtime inputs/dependencies verified unchanged before and after,
manifest SHA536c50bfa79e65d2e7f420e761fd0c4b0d62303dd53e2e61d53c6ccdaa19bd5c.

IMPORTANT:initial commentary guessed a sanitary label from shared rail module.
Exact captured source proves failing ID is electrical device type=receptacle,
room95fd6be2-0db2-483f-9d51-775b461360a0. Do not report a sanitary annotation
failure or infer WC relocation caused it. RCA/replay of exact current device
source must distinguish existing capacity bug from a new regression.
Current actual source captured at
scratch/sanitary-placement-expanded-api-portfixed-20261026/test_phase28i_report_actual_co0/source-input.json.

Do NOT call sanitary interference fully repaired from calculator2positive
tests:current actual persisted geometry still needs independent sweep check,
all S5mutations,successful full export,new native and CI/exact-SHA Cloud/live.
No routing cap increase,source/scale/font changes,hidden rows or deploy allowed
as a substitute. Broad CAD-related regression856PASS49.12s,exit0,0errors/skips;
receipt:sanitary-placement-cad-related-regression-20261026.xml. This does not
override the actual API Generate400FAIL or prove deployment acceptance.

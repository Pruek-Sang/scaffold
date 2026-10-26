# Phase28I Electrical Spatial Source RCA - 2026-10-23

## Task Identity

EL-SPATIAL-1, Phase28I, Artesia self-review. Goal ACTIVE, NOT COMPLETE.
Canonical dirty worktree: D:/Linux_Work/SCAFFOLD_canvas_detail;
HEAD 299a94b6693ba2fc1a2620d8b5be5b0708818763 is NOT the full source identity.
No reviewers, new worktree, production DB changes, or deploy authorized here.

## Authority References

- AGENTS.md; .planning/ROADMAP.md; .planning/STATE.md;
  .planning/phases/28-engineer-ready-cad-cross-artifact/28-SPEC.md,
  28-CONTEXT.md and 28I-PLAN.md.
- Goal attachment 2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt.
- Original vault Artifacts/2026-10-16   Report issuse.md, items7-11:
  actual stair lights/control targets and an exterior rear service pump.
  Example device numbers are historical, not runtime IDs to hardcode.
- SECOND_BRAIN_AGENT_OS.md; 50_LLM_WIKI/AGENT_GRAPH_TOOLING.md;
  testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md;
  governance/REVIEW_PACKET_CONTRACT.md; CAD quality skill.
- PHASE28I_SCALE_AUDIT_VIEWPORT_RCA_20261022.md and
  PHASE28I_AC_CONDITIONING_SOURCE_REVIEW_20261022.md.

Existing room lighting locks, explicit equipment selections, scale, dimensions,
approved overview presentation, and leader separation remain binding. Report
suggestions to hide dimensions or treat every switch as room-only do not
override later user decisions or the explicitly requested inter-floor stair
control group. Stair controls need a source-owned group, not arbitrary cross-room
proximity matching. This is preliminary design, not installation certification.

## Root Cause And Dependency Map

| Owner | Confirmed behavior | Consequence / required boundary |
|---|---|---|
| services/design_runs.py::execute_design_run | Builds MEP basis before architecture snapshot; only copies openings to calculator payload | Frozen stairs/site exist, but do not become electrical calculation inputs or basis dependencies |
| schemas/runtime_house_spec.py::to_calculator_payload | Flattens rooms, forwards discipline fields, no ancillary geometry | Do not assume shaft data reaches engine just because snapshot contains it |
| services/mep_design_basis.py::build_mep_design_basis | Includes rooms and discipline/profile intent, no architecture spatial input | Stair/site edits are not represented in MEP basis hash; own sensitivity RED required |
| calculators/orchestrator.py::_calc_electrical | Room-derived lighting; derived sanitary pump has no selected room | Stair inventory/control scope absent; pump is legitimately not a room load |
| services/mep_geometry_enrichment.py::enrich_mep_calculations_with_geometry | If no route targets, writes all same-floor rooms into circuit.room_ids | Cable estimate is promoted to false physical ownership |
| services/electrical_placement_model.py::build_electrical_placement_model | Room-only draft, room interior candidates; no independent floor identity | Invented memberships place exterior pump inside; actual stair reservation unused |
| services/mep_materializer.py::_room_for_record | Chooses first matching room, then first floor room, then rooms[0] | Mandatory-room persistence silently invents an owner even without enrichment |
| services/mep_materializer.py::_materialize_mep_results | Load/circuit floor derived from chosen Room; rejects placement without room | Existing floor FK cannot currently carry roomless physical ownership end-to-end |
| models/discipline.py and models/geometry_runtime.py | Three electrical tables require room_id and already have floor_id | Verify real schema + transactional writes before DB_GAP_CONFIRMED; no fake Room |
| services/exports.py::_build_generator_input | Converts room_id with str(dev.room_id) | A future NULL would become misleading string "None" unless adapter is repaired |
| generators/mep_dxf_mapper.py::_map_electrical_devices | Uses persisted coordinates if present, otherwise room/floor inset fallback | Must not restore indoor placement after source repair or silently drop devices |

Actual source hierarchy is architecture_geometry.ancillary_geometry.stair_shafts,
not top-level stairs/shafts. Each shaft has bottom/top floor numbers and
properties.stair_geometry with scaffold.stair_surface_source/1, units mm,
reservation_mm. Site vertices and room boundaries use metres. Existing Floor
IDs must be resolved from the same immutable snapshot, never fabricated.

Required flow:

    immutable architecture snapshot + electrical intent + profile
      -> explicit spatial calculation basis/hash
      -> calculated inventories and source-owned control groups
      -> route measurements, NOT invented room membership
      -> floor/optional-room placement -> real typed rows
      -> export projection -> actual DXF/native/live readback

## Acceptance Contract And Subtasks

| ID | MUST / scope | Acceptance evidence | Current state |
|---|---|---|---|
| ES1 | Freeze applicable stairs/site/floor/building geometry and placement policy before calculation | Actual spatial changes affect basis hash, JSON round-trip stable, immutable input unchanged; actual API snapshot binds same source | Source-freeze dependency locally checked; inventory/policy consumers OPEN |
| ES2 | Keep physical ownership separate from route measurement coverage | Raw vs enriched selected room IDs unchanged; route basis/targets/length independently traceable; roomless pump retained | Existing genuine RED |
| ES3 | Actual exterior service pump, not arbitrary room fallback | Within source site/outside actual building near service-room geometry; existing calculated count, power, ID and explicit user locations preserved; missing geometry is explicit gap | Not implemented |
| ES4 | Actual stair light/control group on each served floor | New calculated inventory, real light IDs inside actual reservation, actual controlled IDs from both served levels, same control group/circuit ownership; no dummy room/light | Existing genuine RED |
| ES5 | Safely persist floor-owned optional-room electrical facts | Real schema + transactional owned-row read/write evidence; floor/project/run/link/value/FK integrity; no false Room; migration up/down and non-null-room controls if required | Schema foundation locally checked after genuine RED; actual source/export roomless flow OPEN |
| ES6 | Preserve correct room-bound output | Bedroom/bathroom exactly1light, explicit AC selections/counts/power, existing devices and dedicated quantity; general 1/2/3floor and orientation regression | Only existing2room-lock checks PASS so far |
| ES7 | Same-source export, CAD and value parity | Actual DB IDs/metres -> generator millimetres -> downloaded DXF entities and control IDs; counts/VA/W/phase/cable values agree with calculator, no "None" room ID or inset substitution | Not run for repair |
| ES8 | Geometry and presentation remain usable | Real routing/control/leader/bbox/dimension/scale tests + AutoCAD AUDIT/save/reopen/plot and inspection; no dropped devices or relaxed protected text | Not run for repair |
| ES9 | Exact-source regression and real Cloud | Full local suites with actual exits, real CI/deploy health/API/UI/download/isolation on exact SHA; compact critical artifacts only | OPEN; do not deploy failing baseline |

NON_GOALS: adding lux or installation safety certification without inputs;
reference values as engineering truth; additional CAD beauty expansion; user
manual CAD editing; independent business document correctness/template closure.
The last two remain DEFERRED, not PASS. Available document values/materials/
quantities/units still must display completely per current Goal.

Implementation order after each dependency's own RCA/RED: ES1 frozen source;
ES5 ownership representation if proven necessary; ES2/ES3/ES4 general source
algorithms; persistence/export adapters; genuine downstream verification. Do
not detach ES2 and drop the pump while claiming a complete fix. Do not introduce
an exterior Room solely to satisfy NOT NULL. Migration is NOT authorized by
this initial document: first record actual failure and justify why immutable
JSON alone cannot safely satisfy the required typed persistence consumers.

## Verification Log Before Production Changes

23Oct existing source tests, real recorded input SHA256
a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915:
5FAIL2PASS2.59s, exit1, 0errors/skips. Failures: stair light IDs floor1/2,
stair controlled light IDs floor1/2, pump membership enrichment. Both bedroom/
bathroom one-light locks PASS. Full tracebacks/JUnit and immediate actual exit
receipt: scratch/el-spatial-existing-source-red-20261023.log/.xml/-result.json.
These are baseline RED, not repaired output or new native/Cloud proof.

Owned PostgreSQL16 initially not listening; process/listener absent. Restarted
only existing scratch/phase28i-postgres-isolated-20261009 on127.0.0.1:55439.
Readback confirms scaffold_report_red_20261016 and that exact data_directory,
revision029_phase28h_provisional_catalog. information_schema confirms NOT NULL
room_id and floor_id on electrical_loads/electrical_circuits/
electrical_device_placements. This is not a Neon outage and no remote DB was
contacted. Schema metadata alone is NOT the required write RED.

## Known Risks / Unverified Items

- Required spatial policy must be explicit and deterministic. No inferred
  installation clearances, mounting heights, lux, cable path or engineer signoff.
- Roomless source semantics affect shared/floor-wide circuits too. Preserve
  explicit room selection and reject unresolved/mixed-floor ownership honestly.
- All historical broad-suite observations remain open unless specifically
  retested. Existing scale/native receipts keep their original source identities.
- Graphs/BM25 are navigation, not runtime proof; refresh after final docs only.
- Current-user Arial approval/repair already performed; do not repeat/widen it.

## Actual New RED And DB Gap Decision

Before production edits, named1103source/dependency freeze
scratch/el-spatial-red-manifest-20261023.json SHA256
6d05f4283d2a34efbcc05dd51aaa600d72aa9a2f0d94e547b227a2b9bdfea082
verified unchanged. Actual API/PG new2tests FAIL19.94s,exit1,0errors/skips:
scratch/el-spatial-api-red-20261023.log/.xml/-result.json and owned evidence
under scratch/el-spatial-api-red-20261023-files. All THREE real pump rows
reject NULL room ownership with asyncpg NotNullViolationError. Each attempted
update was scoped by exact API-created row/project/run IDs and individually
rolled back; actual before/after ownership rows agree. Full error/tracebacks
are retained in persistence-rejections.json, not suppressed or expected PASS.
Separate actual-source geometry test proves pump is inside a ground room and
export retains that same erroneous owner and coordinate (not a renderer drift).
This does not yet prove exterior service-point selection, native or Cloud.

DB_GAP_CONFIRMED: EL-SPATIAL-1 optional physical room ownership, LOCAL schema
and transactional evidence. Existing immutable JSON can express a floor-owned
roomless device, but the mandatory typed electrical row/placement consumers
cannot persist it without a false Room FK. Existing floor_id/project_id/run_id
and circuit/load links already exist; no new Floor or sentinel Room is needed.
A prospective migration must relax ONLY these room FKs while retaining known
room FKs/floor ownership and actual up/down/constraint proof. No migration has
been written/applied by this checkpoint; remote schema state unverified.

Hash sensitivity first2FAIL1PASS1.30s,then stronger source contract3FAIL1PASS
1.24s;actual API frozen-source contract1FAIL11.21s,exit1,0errors/skips.
Immediate durable receipts in scratch/el-spatial-basis-red-20261023-result.json,
el-spatial-source-contract-red-20261023-result.json and
el-spatial-source-contract-api-red-20261023-result.json. Stronger named1103
freeze960c7530c70c849976a1fbfc4e1c7944f33aae7189233634d2103c11e850a27a
verified unchanged before production. These cohorts overlap; do not sum them.

Next limited production dependency: freeze an explicit
scaffold.electrical_spatial_source/1 in MEP basis AFTER actual architecture
snapshot construction and forward that same source into calculator payload.
Copy applicable floors/rooms/boundaries/walls/openings/stairs/site, excluding
only run-association IDs from row copies so identical source replays do not
change their engineering basis merely because a new run UUID was allocated.
Keep source IDs/status/spec/project lineage and actual coordinate units/data;
do not include unrelated roofs/structural geometry. Missing architecture keeps
the existing no-spatial pure-calculator contract, not fabricated geometry.
This step alone does NOT repair pump placement, create stair inventory/control
groups, authorize release or close all of ES1. Those remain downstream work.

Additional downstream owners found before implementation:
generators/lighting_rcp_generator.py::_views requires each device.room_id in
room_floors and prohibits inter-floor controls; dxf_architectural_views.py::
_rcp_devices_for_floor similarly requires room-contained devices/same-room
controls. Both need explicit actual stair-group/floor scope, not blanket removal
of guards. geometry_selection.py::load_atomic_room_geometry filters room IDs
only for architectural rows; it is NOT evidence that device loading drops NULL
rows. Inspect actual export device query separately before changing selectors.

Actual exports.py::_load_geometry_rows filters exact project/run, NOT room_id;
no selector broadening is necessary there. Preserve its isolation constraints.

ES1 source-freeze dependency local results on named1103freeze
abd6e1b26e537866c9d4b9666329bc1a3d34e0454bc2c02b63055425a65ff250:
147PASS3FAIL46.25s,exit1,0errors/skips. All4new spatial tests PASS. The3FAIL
names AND diagnostic messages match the saved21Oct expanded cohort exactly:
two panel oracle/way cases and obsolete implicit-kitchen HVAC count. They
remain failures, not waived. New API cohort6FAIL1PASS31.81s,exit1: actual
frozen-source contract PASS; optional-room/pump geometry and4stair instances
remain FAIL. Separate actual default1P API -> DB -> downloaded CAD/XLSX/SLD
test PASS117.28s,exit0; same-source values/hash/control readbacks are tested,
not native/Cloud. Immediate exit receipts in scratch/el-spatial-source-freeze-
{regression,api,export}-20261023-result.json. Source verified unchanged after.

Next ES5 implementation authorized by the LOCAL DB_GAP_CONFIRMED above:
migration030_electrical_optional_room only relaxes room_id on the3electrical
tables. Existing floor/project/known-room FKs and indices stay intact. No data
rewrite/default/sentinel, no migrations to remote DB. Downgrade must refuse if
any roomless facts remain rather than inventing ownership or deleting them.
Add actual migration-function up/down within rollback transactions plus known
room/floor FK and unchanged-row controls. This only enables representation;
it does not by itself claim actual pump/stair source generation fixed.

## Final Local Schema Dependency Evidence

Migration030 and matching3ORM optional-room fields implemented. Only room_id
nullability changes; no data defaults, row rewrites, FK/index removal or new
Floor/Room. Actual owned local DB now at030_electrical_optional_room, with
room_id YES and floor_id NO on all3tables. Remote DB untouched/unverified.

Named1104source/dependency manifest
scratch/el-spatial-owner-schema-manifest-20261023.json SHA256
e0d52b85bfca8735b3ebad26e2b6ca3272ae628d7d2dcb48f5093759f7e87e35
verified unchanged after tests. Final actual API cohort4PASS1FAIL22.53s,exit1,
0errors/skips. Passing cases: real NULL-room savepoint writes/readback for all
3actual pump rows; actual frozen source; actual migration-function downgrade/
upgrade inside rollback transaction; refusal to downgrade with an actual
roomless pump row. The last test's refusal is the expected data-loss guard,
not suppression of a product generation failure.9real constraint rejections
confirm required floor and known floor/room FKs still apply (23502/23503).
Full existing engineering rows compare exactly before/after probes/migration.
No monkeypatch/stub/DB substitute; Alembic Operations.context uses its actual
MigrationContext and live PostgreSQL connection. No historical migration bytes
changed. Actual exterior pump geometry remains the1FAIL, not waived.

Receipt scratch/el-spatial-owner-schema-api-20261023-result.json,JUnit SHA256
1f0d42ca42795ce1b5050294bad24ed0ac01b69ab520ed75067ee9152e5e11bb.
Separate114controls PASS4.55s,exit0,0errors/skips:
scratch/el-spatial-owner-schema-controls-20261023-result.json,JUnit SHA256
b5307080479af04a14de0d3eae5121394b2aa6bc4f61b01bd7f3bd669d9cd22a.
Scopes: new spatial source, AC/hash policy, existing placement model,
architecture snapshot, runtime spec and calculation evidence. These overlap
earlier147/4cases; no summed unique total/full-suite PASS is claimed.

Earlier default1P actual downloaded CAD/XLSX/SLD PASS belongs to source-freeze
manifest abd6e1..., BEFORE migration/ORM changes. It is not relabeled as a
post-schema native/Cloud run. No renderer, inventory, physical coordinate,
engineering formula/value or layout/scale changes were made in this turn.
Existing4stair API failures and source membership RED remain open. Keep
3panel/HVAC historical failures and broader20observations/full suites open.

Independent read-only cleanup verification captures16unique API-created test
project IDs across this turn:0projects/runs/rooms/loads/circuits/placements
remain. Receipt scratch/el-spatial-owned-cleanup-20261023.json. This verifies
captured owned resources only, not an arbitrary global cleanup claim. No
push/deploy/Actions upload/native/gallery replacement in this turn. Cloud/CI
runner state not refreshed here; prior0registry is historical, not a fresh
outage diagnosis. Goal ACTIVE, NOT COMPLETE.

## Changed Files And Next Exact Owners

- services/mep_design_basis.py: copied applicable electrical spatial source
  and hash dependency; absent architecture does not fabricate one.
- services/design_runs.py: freeze after complete architecture; same copied
  source forwarded to calculator payload. Calculators do not consume new
  spatial inventories yet; this is not ES3/ES4 completion.
- models/discipline.py; models/geometry_runtime.py; migration030: optional
  physical room with existing required floor and preserved FKs.
- New unit/integration tests named above: genuine RED plus actual source,
  constraint and transactional migration controls.
- Current authority/Goal and this RCA/vault append: truthful dependency status.

Next implementation must fix enrichment membership and floor-owned drafts/
materialization together with actual exterior placement, using frozen site/
building/service geometry. Then add calculated stair inventory and true
two-level control groups with RCP model/view support. Do not mark the NULL
schema foundation as a placement fix or use blanket exceptions for every
roomless device. Require own actual source/API/export RED per dependency;
full package/native/readability/value parity and exact-SHA Cloud remain gates.

Final status documents/Goal/vault amended without changing user comments:
vault225906bytes SHA256d31f71518e722d27ce316a12467cc1710b17e841ed3ebc0e185458eda16d7d06;
entire222966-byte preimage prefix preserved,backup SHA256
0aec2ff01929be3257bd0f34509ff19710770640596f20602d273859984072f0.
Fresh named1104post-doc manifest3d411a11eb0f38295dc4bf65917c937ce7199a70825041d9370b8e36569a2408
differs from final tested schema manifest ONLY in AGENTS.md status text;
no product/test/dependency drift. Receipts scratch/el-spatial-vault-prefix-proof-
20261023.json and el-spatial-post-docs-delta-20261023.json. This is not another
test run. Refresh canonical CodeGraph/docs graph/Graphify/agent BM25 after this
final document edit;never synchronize product RAG or remote database here.

## ES2/ES3 Pump Algorithm Amendment - Before Implementation

Previous Goal turn is PROGRESS: actual frozen-source/schema state changed and
new real-write evidence exists. Fresh23Oct reads verify final1104post-doc source
unchanged, actual owned PG on55439 at030, current CodeGraph/context and agent
BM25 route back here. No remote state is inferred from prior runner receipts.

Implement a calculation-owned site-equipment location recipe, not an export
coordinate exception. Frozen effective electrical policy identifies eligible
roomless load types (pump), service room types (utility/utility_room/kitchen),
and a0.4m PRELIMINARY drawing-anchor offset. This is NOT certified physical
clearance. Preserve explicit room-selected pump inputs and actual calculated
quantity/W/VA/circuit IDs; no reference engineering values or project IDs.

Use actual lowest floor and its existing ID; ordered source site polygon with
one marked road-frontage edge; valid ground-room boundary polygons; actual
wall segments/thickness and reserved stair surfaces as exclusions. GEOS/Shapely
does polygon predicates/union/distance; no guessed room rectangle or convex-hull
building fill. Deterministic candidates along service-room edges, on both sides
at the profile offset. Reject points outside site, in source coverage/walls/
stair reservation, or in enclosed holes. Rank rearward relative to actual
frontage,then proximity to service sources,then coordinates. Reserve distinct
anchors for actual calculated quantity. Missing/invalid/exhausted source stays
an explicit NEEDS_DATA error, not first-room/inset fallbacks or dropped devices.
Source coverage is preliminary and incomplete installation facts remain gaps.

Calculate spatial_placements in electrical engine output before route sizing.
Geometry enrichment uses these exact coordinates as route targets, records
route_target_room_ids separately, and NEVER overwrites physical room_ids.
Keep unchanged non-pump memberships and existing minimum conductor safeguards.
ElectricalPlacementDraft gains optional room plus independent actual floor ID;
placement/source hash records site scope. Typed materializer resolves floor
from same run source,validates associations and persists NULL for site owner,
not _room_for_record's arbitrary Room. exports.py must preserve actual NULL,
not string "None". Existing exact-project/run row selection needs no broadening.

New genuine engine/placement/source RED and actual pump API RED must precede
repair. Follow with winding/order/translation/determinism/count/value/explicit
room controls, actual API typed rows/projection/downloaded entities and native
inspection. Full stair electrical inventory/control work is separate and stays
OPEN; source helper must not relabel unrelated room lights to make it pass.

## Pump Repair Execution Evidence And Test Source Correction

Before producer repair: pump-placement-red-20261023.log/.xml actual3FAIL1.72s,
exit1, plus actual fresh API exterior-source1FAIL10.95s in
scratch/pump-placement-api-red-20261023.*. Immediate receipts retained, named
1105source6426c4235d570459b84097a92839aa886650e6fe2ad6a4f93bdfa9ede3f0ef35.

Self-review found the new positive unit fixture was the historical16Oct source
with TWO frontage flags. The new engine correctly refuses that ambiguity. Do
not call it a valid current positive source or waive single-frontage validation.
Keep original bytes/hash unchanged and add explicit rejection control. Current
positive tests use ONLY the immutable input_snapshot in the EXACT pre-fix real
API readback from el-spatial-source-freeze-export-20261023-files, copied intact
to tests/fixtures/phase28i_site_equipment_api_input_20261023.json SHA256
bc6fb1f603510de5e952eb8e9dfbac4ac7f28fed6498b9c879051610c5b0c07a.
Cached calculations/BOQ in that archival response are NOT expected outputs or
engine replacements. Recompute all9disciplines using RuntimeHouseSpec and
actual snapshot IDs/geometry. This positive replay is a different source
identity from the16Oct3RED; do not claim same-fixture RED/green. The pre-fix
actual API RED already proves the valid current-source placement failure.
The archival API response omits spec_id on its top-level run; test lineage
therefore validates actual project/run and all room/floor source_spec_id values
against architecture.spec_id,not a fabricated API field.

Implemented owners: calculators/site_equipment.py (source polygons,wall/stair
exclusions,actual floor and frontage-relative service anchors); frozen policy
in mep_design_basis.py; _calc_electrical emits actual spatial_placements;
enrichment uses exact site points and separate route_target_room_ids without
writing room_ids; source placement model persists optional-room/floor scope;
materializer resolves actual floor/single-room/shared scope; export preserves
NULL rather than string "None". No new schema migration in this turn.

First actual API geometry/projection recheck1PASS11.10s,exit0,0errors/skips;
source pump retained1quantity,calculated W/VA/circuit,room_ids=[],ownerNULL and
same DB-metre/export-millimetre coordinates. Local example anchor2.45,14.755m
is an OUTPUT of source geometry,not a runtime constant or safety clearance.
Actual downloaded DXF/native/Cloud evidence is not established by this check.

Self-review controls: actual quantity1/2/3, source list reversal, deterministic
repeat/translation, explicit room-selected2pumps1500W/2000VA and original
ambiguous-frontage rejection all pass. Initial selected controls43PASS1ERROR
was a test invocation environment error (omitted owned DATABASE_URL,attempted
default PostgreSQL),not engineering RED/Neon outage. Preserve that receipt;
re-run semantic test against owned55439 rather than marking it passed.

Initial actual API cohort5PASS1FAIL18.00s: migration positive roundtrip now
correctly refuses because default pump genuinely has NULL owner. Preserve the
FAIL log. Repair the test's obsolete positive precondition through PUBLIC spec
revision selecting a real kitchen Room + explicit750W pump; assert that exact
user selection/power/ID survives. Do not invent a Room FK/delete rows to force
downgrade. The separate real exterior-row lossy-downgrade rejection remains
unchanged. This is a test-contract correction,not lowering a migration guard.

Named1107broad source2eb26f3eb58a367c3def0a6e1a6e8baf0f31ec30962818cf21f9bcb3b8d5f70e:
122selected controls PASS5.67s,exit0,0errors/skips. Broader actual API/export/
compatibility run is still running at this checkpoint. No release/full-suite/
native/Ref80/Cloud claim or gallery replacement yet. Goal ACTIVE.

Broad actual8-case API cohort completed6PASS2FAIL129.98s,exit1,0errors/skips,
receipt pump-placement-broad-api-20261023-result.json. Fresh default1P downloaded
CAD/XLSX/SLD and semantic typed-placement proof PASS. Remaining migration
positive is correctly refused because7lighting/receptacle load/circuit groups
now also have shared floor ownership,not because the selected pump lost its
Room. Positive compatibility fixture therefore uses public circuit grouping
limits1light/1outlet per circuit plus its explicit room-selected pump. It keeps
all actual devices/quantities and leaves the lossy-roomless downgrade guard
unchanged. This is a legitimate known-room-owned compatibility input,not data
rewrites or arbitrary fallback ownership. The other broad FAIL is the saved
legacy A-to-G brief's50sqwah versus12x16m conflict;it fails before design and
does not prove or disprove changed electrical execution. Preserve negative
site consistency rules and do not silently reconcile it for green acceptance.

## Current Pump / Native Checkpoint - 2026-10-23

Final named1107freeze74102343950a95853d37b24adf78621962370a342f69e677d7d6858d29dc7ad2
verified unchanged:171selected controls PASS34.80s,exit0;6actual API/semantic
tests PASS23.71s,exit0,0errors/skips. Tests cover proper exterior source,
quantity/value/room override,actual NULL DB ownership/projection,migration
known-room input up/down and refusal to lose real roomless facts,retained FKs,
typed device/control lineage,and physical scale/viewport/title controls.
Not a full-suite pass. Preserve the broader6PASS2FAIL receipt and legacy A-to-G
site-conflict failure;do not sum overlapping cohorts or claim it reached new
electrical execution. Old report-stair fixtures/readers require separate
current-source/nullable readback work;stair lights/control groups stay OPEN.

Receipts scratch/pump-placement-final-{controls,api}-20261023-result.json.
JUnit hashes40d34967b4f0c6e10b342fe3974cb49a4b3b8785016ef44ee1404da48fcbe050
and f09370daaef8c71ac1f8bdd2e720ef7246660850b5d584ba225a5379b2de3c30.

Actual default1P downloaded package SHA256
ef0c59016c371694114ab9cf02c0cec5bbe8924d0f3da1ad9ba978fe5ee4c2e1
belongs to broad1107freeze2eb26f3...,not a new final-API export. Independent
manifest comparison shows ONLY the integration positive migration fixture
changed between that producer and final7410freeze;product/reader/dependency
bytes unchanged. See scratch/pump-placement-native-source-delta-20261023.json.

## Visual And Runtime Evidence

Fresh actual AutoCAD open/AUDIT/save/reopen/plot for4files:9A+19E+12P+2S=42pages,
all native AUDIT0found/0fixed;exit0. Source-bound generic drafting/scale/
sanitary-schedule/panel numeric inspector PASS42,errors=[] in native-inspection.json.
This is NOT combined native acceptance: shared RCP exact-face check FAIL on
E-101 and E-102 (Arial-ItalicMT instead of Regular),16source curve legs retained.
Receipt native-rcp-inspection.json. No font assertion reduced or failed receipt
replaced. Native root scratch/acceptance-runs/pump-placement-native-20261023.

Read actual E-201 layout-03.png: exterior pump callout is outside near Utility,
with reference/legend and1:100scale. Living-room multiline name/area looks
crowded and needs reinspection with correct font/actual bounding boxes;do not
claim full visual/Ref80 clearance from generic PASS alone. Publish as a new
clearly FAIL-labelled diagnostic note,not replacement for approved old gallery.

Read-only current HKCU Arial(TrueType) entry exists at the approved path and
arial.ttf SHA256b3658eadae55e682b5f69eb64c439c1ecc8f196c0bb8d4756d145d13bc86476a
matches prior repair. Current GDI+ Arial family reports Regular/Italic/Bold
available,session1. Thus this is NOT the earlier absent registry entry proved
again. No registry write,font reload/replacement/re-registration or unrelated
host changes this turn. Next font RCA: repeat known previously-passing source
on this same host and inspect native font resolution/style before choosing a
repair. Do not guess that registry or product code alone caused recurrence.

## Evidence Matrix

| Requirement | Evidence | Verdict / gap |
|---|---|---|
| ES1 frozen source/hash | Actual source sensitivity,API readback,policy hashed | LOCAL_CHECKED dependency;full scope still includes stair consumers |
| ES2 room membership vs route | Actual recomputation + site targets/route length | LOCAL_CHECKED pump;other roomless dedicated intents need broader regression |
| ES3 exterior pump source | Actual source,DB,projection,downloaded power sheets,E201 native image | LOCAL_CHECKED preliminary pump,not installation certification |
| ES4 stair inventory/control | No new physical source repair | OPEN,not inherited PASS |
| ES5 typed ownership | Real6API/semantic,known-room migration/refused lossy downgrade | LOCAL_CHECKED;no new migration/remote DB mutation this turn |
| ES6 regression |171selected +6actual tests;older broad failures kept | Partial,not full unit/integration or scenario-family closure |
| ES7/ES8 full exports/native | Actual1P CAD/XLSX/SLD;generic42page proof | Combined native FAIL on font;crowded room label needs inspection |
| ES9 exact-SHA CI/Cloud | No new remote execution | OPEN;no push/deploy/upload |

Self-review verdict: IN PROGRESS / NOT RELEASE READY. Next safe work is native
font discrimination,stair source/control groups and remaining routing/source/
full-regression defects. No automatic default Room for unknown equipment and
no deletion of report failures to make a green suite. Preserve name/scale/
dimension clarity,all Ref80/value/lineage/native/live gates. Goal ACTIVE.

Final documentation/evidence preservation:19captured owned API project IDs
(including exact failed legacy brief project) independently absent with0runs/
rooms/loads/circuits/placements;receipt pump-placement-owned-cleanup-20261023.json.
This is captured-resource proof,not independent proof for uncaptured semantic
fixture identities. Original vault225906-byte prefix retained in full;new
228253-byte report SHA2569c9044714cd97de33c33acbe3e7635fd32617597500d2634a275603289f7af6b.
Original Latest Snapshot body retained byte-for-byte;new diagnostic note/image
does NOT replace previous accepted sheets. Image SHA256
8e6737a317621eef23b0dfb73a47b2d19e0aa6da03c6640aa753602d2ff93ba8.

Fresh25-row audit regenerated after archiving the old pack at
scratch/cad-quality-current-state-pre-pump-placement-20261023:14LOCAL_ONLY,
2LOCAL_TEST_ONLY,4NEEDS_IMPLEMENTATION and other shallow/promotion/separate
statuses;0PASS_WITH_EVIDENCE. Report generation exit0 is not25-row acceptance.
Its static references/old next-Claude note are not executable instructions or
new proof. Current no-reviewer override and actual graph refresh remain binding.

Final1107post-doc source manifest2966c0c11815f9a79058268fe21314e70f8294a596da36ad5a2d1959ad42c29f
differs from final171/6test source ONLY in AGENTS.md status text;product/test/
dependency bytes unchanged. Receipt pump-placement-post-docs-delta-20261023.json.
Ruff selected9owners/tests exit0. Refresh canonical CodeGraph/doc graph/Graphify/
agent BM25 after this final edit;do not synchronize production RAG/remote DB.

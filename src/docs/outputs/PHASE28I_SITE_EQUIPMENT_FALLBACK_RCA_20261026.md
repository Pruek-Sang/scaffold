# Site Equipment Fallback Source Loss RCA

Status:LOCAL_SOURCE_REPAIR_API_NATIVE_VERIFIED;full Goal ACTIVE,not released.
Broad baseline completed before subsequent source/test edits:1307PASS11FAIL
995.37s,exit1,0errors/skips.1318cases across7files;all1167runtime/dependency inputs
verified unchanged. Manifest d0dd57b40e5e1cff6e6a8d7f389deadd68cff73d934af7b1b8968d17654b3783.
Receipts:scratch/wet-detail-broad-regression-20261026.log/xml. Remaining11:
2old full-detail reservation assertions,3pump owner assertions,4SLD intersection
assertions,house matrix crossing and live-scenarioB crossing. Earlier dimension
and dimension/media-contract failures no longer fail. Not a release PASS.

## Two Distinct Findings
Historical mapper pump assertions assume default pump.room_ids contains two
rooms. Current orchestrator preserves explicit room ownership,or emits site
spatial_placements from frozen site/service geometry. Room membership and
service_room_ids are not the same thing. Existing actual recorded engine and
placement tests already require default pump.room_ids/source_room_ids=[],
owner_kind=site,exact supplied coordinates and physical-clearance needs_data.
Do not restore invented room membership merely to make old assertions green.
Legacy unit input _one_phase_spec lacks electrical_spatial_source,so its
unowned pump has no site location;do not fabricate one in that test either.

Separately,a genuine renderer fallback loses AVAILABLE source coordinates.
Exact existing API fixture phase28i_expanded_sanitary_source_20261025.json,
SHA308fd51a230aee7424b347b6261fbf67abefa5de513f1127fa3a4fd59a64bd7b:
C21 pump quantity1,room_ids=[],one frozen site location with TWO service rooms.
Read-only diagnostic removes only the persisted pump from composition,then
calls actual _map_electrical_devices. Expected(9850.1,9785)mm from calculator;
actual(6475,9835)mm,room=None,properties={}. No core mocks or altered calculation.
Removing a persisted projection is a unit missing-projection control,not a new
actual API run or evidence the current persisted happy path uses wrong points.

## Root Files / Flow
calculators.orchestrator._calc_electrical consumes frozen electrical_spatial_
source via calculators.site_equipment.site_equipment_locations and emits
spatial_placements,empty room_ids and physical status/provenance.
electrical_placement_model.build_electrical_placement_model already consumes
that schema into stable source-linked site drafts without rerouting/recomputing
their supplied coordinates. Persisted export devices preserve those positions.
generators.electrical_models parses circuit values but has no spatial_placements
field;do not add a global empty field and silently change every old model hash.
generators.mep_dxf_mapper._map_electrical_devices fallback instead uses
room_ids or [''] and _derived_room_point,ignoring the original available
calculation spatial source. Existing devices keep their coordinates correctly.

## Repair / Acceptance Contract
R1 MUST reproduce missing-projection RED from exact real input,with original
quantity1/two service rooms,unchanged input,correct ID/coordinates/floor/owner.
R2 MUST consume authoritative frozen site locations through the EXISTING
placement consumer for missing projections only;validate same source circuit,
quantity,floor identity and schema. Never silently repair malformed source by
placing equipment on a grid or borrowing room membership. No engineering
recalculation/new positioning recipe,site clearance certification or hash waiver.
R3 MUST retain persisted devices unchanged,projection idempotence/deterministic
ordering,and room-owned quantity/unique-ID controls. Physical-floor/source
properties must be copied independently,not aliased back to immutable input.
R4 MUST update obsolete room-owner assertions only against the documented
contract,replace them with explicit unowned/owned checks and keep real two-
service-room versus one-equipment coverage;do not weaken quantity/identity tests.
R5 MUST run relevant calculator/placement/mapper/actual export/native checks;
keep current broad result separate from subsequent edits,then whole regression
and exact-SHA CI/Cloud/live before any release. No budget/font/scale changes.

## Current Scope
Local source repair and fresh normal actual API/native verified below. Full
Ref80/bathroom B1-B10/old-run compatibility/mutations/whole regression and
exact-SHA CI/Cloud/live stay OPEN. No push/deploy/Actions upload.

## Permanent RED Before Production Edit
New backend unit uses exact existing API source fixture,not dummy engineering
data. Missing-projection positive and6source-corruption negatives fail;existing
persisted projection control passes:7FAIL1PASS6.42s,exit1. Receipt:
scratch/site-equipment-fallback-red-20261026.xml. It checks exact supplied
coordinates/stable ID/floor/mounting/quantity/room scope,unaffected devices,
idempotence,source/topology immutability and no nested-source aliasing.
Corruptions:schema,floor number/foreign floor ID,NaN/boolean coordinate,
location count. Existing code returned a grid point rather than rejecting them.

## Related Idempotence RED / Second Root
Initial repair8PASS7.07s,then related31tests:27PASS4FAIL50.10s. Old owner
assertions changed only to actual owner contract;unique-ID quantity1/3 controls
now use real calculator user loads with/without explicit room ownership rather
than overriding only typed topology quantity. These4controls expose another
existing-path defect:repeat projection changes ONLY device.source_status from
derived_preliminary to user_provided. Read-only dataclass field diff confirms
no position/value/ID differences. Not evidence site fallback introduced it:
these inputs have no spatial_placements and never enter the new site consumer.
Existing branch builds projected_ref with derived_preliminary for an authored
deterministic_room_inset,but replaces DTO source_status with circuit.source_status
instead. Use projected_ref.source_status consistently,keeping calculation source
reference unchanged. Retain the four real idempotence REDs,not remove assertions.

## Implementation / Final Local Evidence
_calculated_site_projection reads the original calculated circuit when a
dedicated projection is wholly missing. Declared spatial source must have
valid list/count/finite nonboolean coordinates;existing placement consumer
validates schema/ordinal/owner/floor. Exact floor UUID must exist in composition.
Use its stable IDs/mounting/metre coordinates converted to mm and deepcopy
properties;pass restored drafts through existing electrical-value enrichment.
No new typed topology field/hash format,engineering formula,room/site placement
recipe or migration. Present projections remain on the existing path;partial
quantity mismatch still fails,not silently filled or repaired.
Existing deterministic_room_inset path now uses projected_ref.source_status
for the DTO too. User-provided load provenance stays in calculation_source_ref;
it cannot promote a derived geometry coordinate on repeated projection.

Final related31PASS266deselected47.12s,exit0;site source/public-projection8PASS
8.56s,exit0;Ruff and scoped git diff --check exit0. Whole-suite baseline above
predates these changes;do not claim remaining8 or a new full PASS count.
Unit now calls synchronize_dxf_composition_with_mep as well as the mapper and
checks exact devices/input immutability. No skip/xfail/core mocks/assertion
removal. Original room-membership assertions replaced with strict actual empty
owner checks and BOTH real calculated explicit-room/unowned quantity1/3 cases.
Real captured source retains one pump/two service_room_ids coverage.

## Fresh Actual API / Native
New protected-expanded-hallway real Brief/DB/Generate/Download1PASS158.13s,
exit0,original A/E/circulation and8wet-room dimension checks retained.
Sourcebf32eff20f451a136fe9931b99b6aba09c745c95ddeb61c640cf9b360c2e7401.
Exportc60f76a2-ee90-499b-b525-9c1d764765de.
ZIP7de261e8588438866e3bd282b24ca7e8c0eeb1dba6b0a8ab7bb1e919bb5c13ef.
1168runtime/dependency inputs unchanged before/after API/native;manifest
scratch/site-equipment-fallback-api-freeze-20261026.json,
SHA24179310532dca94ba1cf69a89de2e3cbc5ae20067918d9b6cd37366f2edaeb9.
This normal API path is a regression check,NOT an actual API missing-projection
test. Missing-projection behavior is proven by real-source unit/public consumer.
Raw API log/XML:scratch/site-equipment-fallback-expanded-api-20261026.

AutoCAD audit/save/reopen/plot44pages A9/E18/P15/S2 on exact downloaded ZIP.
Generic native44PASS physical scale/drafting/panel/sanitary,errors[];shared
RCP21arc legsPASS,exit0. Independent source door/solid-fixture42pairs0conflicts,
not code/installation approval.12font sessions removed with registry/file
unchanged;44published image hashes verified. New native root:
scratch/acceptance-runs/site-equipment-fallback-expanded-api-native-20261026.
Native generic/RCP JSON receipts under scratch/site-equipment-fallback-expanded-
api-native-*-20261026.json. E201 image inspected;prior screenshots not relabeled.
Vault:Artifacts/2026-10-26 Site Equipment Source - Actual API Native CAD Snapshot.

## Review Packet
### Task Identity
Phase28I;Artesia self-review;2026-10-26;canonical dirty worktree
D:/Linux_Work/SCAFFOLD_canvas_detail,HEAD299a94b. Unrelated changes retained.
### Authority References
AGENTS;Goal attachment;28-SPEC/CONTEXT/28I-PLAN;STATE/ROADMAP;Agent OS;
CAD_DOCUMENT_SKILL_ROUTING;AGENT_GRAPH_TOOLING;CAD quality/Graphify skills;
LIVE_ACCEPTANCE_TEST_PROTOCOL;REVIEW_PACKET_CONTRACT;current wet-dimension RCA.
CodeGraph exact mapper query plus direct calculator/placement/model/mapper and
existing recorded-site-source tests inspected;graph navigation is not proof.
### Acceptance Contract
R1-R5 above remain MUST. Whole variation/Ref80/native/Cloud gates not narrowed.
### Changed Files
mep_dxf_mapper.py:missing-site projection consumer and physical-status parity.
test_phase28i_site_equipment_fallback.py:actual fixture/negative/public controls.
test_phase28_mep_dxf_mapper.py:strict current room-owner/real quantity controls.
Scratch diagnostic and this RCA/authority/vault:exact scope/evidence records.
### Evidence Matrix
|Requirement|Evidence|Status|Gap|
|---|---|---|---|
|R1|Actual frozen input7RED1PASS ->8PASS;exact identity/points/floor|LOCAL_ONLY|Actual API missing-projection path not exercised|
|R2|Shared frozen-location consumer;6negative source guardsPASS|LOCAL_ONLY|Full schema/old-run controls still open|
|R3|Real existing/missing public-projection equality/input/no-alias tests|LOCAL_ONLY|Full variation regression needed|
|R4|Recorded site contract plus strict owned/unowned quantities and status|LOCAL_ONLY|No cross-document/business approval|
|R5|Related31PASS;normal API1PASS;native44PASS|NEEDS_EVIDENCE|Whole regression/exact-SHA CI/Cloud/live|
### Verification Log
Canonical cwd. Commands:pytest7file broad baseline;read-only frozen diagnostic;
pytest new8RED/green;related31;public projection8;scoped Ruff/diff --check;
actual API;freeze --verify;native CLI;generic/RCP/sweep readers;guarded native
publisher. Exact exit codes/results/log paths above. No Actions upload.
### Visual And Runtime Evidence
New44images and exact-source native receipts above;normal LOCAL API only,not
Cloud/UI/human editing/installation certification or full Ref80/B1-B10 approval.
### Known Risks
Full regression not rerun after latest mapper/test edits. Baseline other FAILs
include reservation/SLD/house-variation/live-B crossing assertions;must inspect
real roles/geometry before any contract correction. Do not just waive metrics.
### Unverified Items
Full current API matrix/regressions,old-run hash compatibility,remaining source
mutations,full Ref80/bathroom B1-B10/new vertical profiles/finishes/3D,exact-SHA
CI/Cloud/live stay OPEN. Human edit/business correctness DEFERRED,not PASS.
